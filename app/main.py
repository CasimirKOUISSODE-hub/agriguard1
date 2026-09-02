import os
import json
import time
import uuid

from flask import Flask, render_template, request, send_from_directory
from dotenv import load_dotenv
from google import genai
from google.genai import types
from google.genai.errors import ServerError

from prompts import AGRI_ANALYSIS_PROMPT

# Nombre de nouvelles tentatives si Gemini répond "surchargé" (erreur 503),
# et temps d'attente en secondes entre chaque tentative.
NB_TENTATIVES = 3
ATTENTE_ENTRE_TENTATIVES = 4


# Chemin racine du projet, utilisé pour trouver le fichier .env,
# le dossier des templates et le dossier des fichiers statiques.
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

load_dotenv(os.path.join(BASE_DIR, ".env"))

API_KEY = os.getenv("GEMINI_API_KEY")

if not API_KEY:
    raise ValueError(
        "La clé GEMINI_API_KEY est introuvable dans le fichier .env"
    )

# Le nom du modèle peut être changé dans le .env sans toucher au code,
# par exemple si vous passez sur une nouvelle version de Gemini.
MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")

EXTENSIONS_AUTORISEES = [".jpg", ".jpeg", ".png", ".webp"]


app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, "app", "templates"),
    static_folder=os.path.join(BASE_DIR, "app", "static")
)

client = genai.Client(api_key=API_KEY)

UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


def analyser_culture(image_path):
    """
    Envoie l'image à Gemini et retourne le résultat sous forme de
    dictionnaire Python, prêt à être utilisé dans le template.
    """

    with open(image_path, "rb") as f:
        image_bytes = f.read()

    # Gemini peut répondre "503 - surchargé" quand la demande est forte
    # sur le modèle. Dans ce cas précis, on réessaie automatiquement
    # quelques fois avant de renvoyer une erreur au producteur.
    derniere_erreur = None

    for tentative in range(1, NB_TENTATIVES + 1):
        try:
            response = client.models.generate_content(
                model=MODEL_NAME,
                contents=[
                    types.Part.from_bytes(
                        data=image_bytes,
                        mime_type="image/jpeg"
                    ),
                    AGRI_ANALYSIS_PROMPT
                ]
            )
            derniere_erreur = None
            break

        except ServerError as erreur:
            derniere_erreur = erreur
            print(f"Gemini indisponible (tentative {tentative}/{NB_TENTATIVES}) : {erreur}")
            if tentative < NB_TENTATIVES:
                time.sleep(ATTENTE_ENTRE_TENTATIVES)

    if derniere_erreur is not None:
        raise RuntimeError(
            "Le service d'analyse est momentanément surchargé. "
            "Veuillez réessayer dans quelques instants."
        ) from derniere_erreur

    texte = (response.text or "").strip()

    # Gemini répond parfois avec le JSON entouré de balises de code
    # (```json ... ```). On les retire avant de convertir le texte.
    if texte.startswith("```json"):
        texte = texte[len("```json"):]
    elif texte.startswith("```"):
        texte = texte[len("```"):]

    if texte.endswith("```"):
        texte = texte[:-3]

    texte = texte.strip()

    try:
        return json.loads(texte)
    except json.JSONDecodeError as erreur:
        raise ValueError(
            "Gemini a retourné une réponse qui n'est pas un JSON valide."
        ) from erreur


@app.route("/")
def accueil():
    return render_template("index.html")


@app.route("/scanner", methods=["GET", "POST"])
def scanner():

    result = None
    error = None
    image_url = None

    if request.method == "POST":

        image = request.files.get("image")

        if not image or image.filename == "":
            error = "Veuillez sélectionner une image."

        else:
            extension = os.path.splitext(image.filename)[1].lower()

            if extension not in EXTENSIONS_AUTORISEES:
                error = "Format non accepté. Utilisez JPG, JPEG, PNG ou WEBP."

            else:
                # Nom de fichier unique pour éviter tout conflit ou
                # écrasement entre deux images envoyées au même moment.
                nouveau_nom = uuid.uuid4().hex + extension
                image_path = os.path.join(UPLOAD_FOLDER, nouveau_nom)
                image.save(image_path)
                image_url = "/uploads/" + nouveau_nom

                try:
                    result = analyser_culture(image_path)
                except (RuntimeError, ValueError) as erreur:
                    # Ces erreurs contiennent déjà un message clair et
                    # utile pour le producteur (ex : service surchargé).
                    print("Erreur pendant l'analyse :", erreur)
                    error = str(erreur)
                except Exception as erreur:
                    print("Erreur inattendue pendant l'analyse :", erreur)
                    error = "Une erreur est survenue pendant l'analyse. Veuillez réessayer."

    return render_template(
        "scanner.html",
        result=result,
        error=error,
        image_url=image_url
    )


@app.route("/uploads/<filename>")
def uploaded_file(filename):
    return send_from_directory(UPLOAD_FOLDER, filename)


if __name__ == "__main__":
    print("AgriGuard - serveur démarré sur http://127.0.0.1:5000")
    app.run(debug=True)
