import os
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

from prompts import AGRI_ANALYSIS_PROMPT


# Charger les variables du fichier .env
load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")

if not API_KEY:
    raise ValueError(
        "La clé GEMINI_API_KEY est absente du fichier .env"
    )


# Initialiser Gemini
client = genai.Client(api_key=API_KEY)


def analyser_photo(image_path):
    """
    Analyse une photo de culture avec Gemini.
    """

    image_path = Path(image_path)

    if not image_path.exists():
        raise FileNotFoundError(
            f"Image introuvable : {image_path}"
        )

    print("Chargement de la photo...")
    print(f"Image : {image_path}")

    image_bytes = image_path.read_bytes()

    extension = image_path.suffix.lower()

    mime_types = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
    }

    mime_type = mime_types.get(extension)

    if not mime_type:
        raise ValueError(
            "Format d'image non supporté. "
            "Utilisez JPG, JPEG, PNG ou WEBP."
        )

    print("Envoi de la photo à Gemini...")

    response = client.models.generate_content(
        model="gemini-3.6-flash",
        contents=[
            types.Part.from_bytes(
                data=image_bytes,
                mime_type=mime_type,
            ),
            AGRI_ANALYSIS_PROMPT,
        ],
    )

    print("Réponse reçue de Gemini.")

    return response.text