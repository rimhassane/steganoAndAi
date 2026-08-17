
import os
import io

import numpy as np
from PIL import Image

MODEL_PATH = os.environ.get(
    'AI_DETECTOR_MODEL_PATH',
    # le modèle entraîné est livré à la racine du projet sous le nom ai_detector.keras ;
    # le chemin par défaut pointait vers un dossier ai_model/ qui n'existe pas, d'où un
    # FileNotFoundError systématique sur la page de détection.
    os.path.join(os.path.dirname(__file__), 'ai_detector.keras'),
)
IMG_SIZE = (128, 128)

_model = None


def get_model():
    """Charge le modèle Keras une seule fois (singleton) et le retourne."""
    global _model
    if _model is None:
        import tensorflow as tf  # import différé : évite de charger TF si la route n'est jamais appelée
        if not os.path.exists(MODEL_PATH):
            raise FileNotFoundError(
                f"Modèle introuvable : {MODEL_PATH}. "
                "Copiez ai_detector_final.keras (ou .keras/.h5) dans le dossier ai_model/."
            )
        _model = tf.keras.models.load_model(MODEL_PATH, compile=False)
    return _model


def predict_ai_image(image_bytes: bytes) -> dict:
    """Prédit si une image est générée par IA ou réelle.

    Retourne un dict : {'label': str, 'confidence': float (0-100), 'is_ai': bool}.
    Convention du modèle (voir train.py du projet ai_detector) :
      score < 0.5 -> image générée par IA (FAKE)
      score >= 0.5 -> image réelle (REAL)
    """
    img = Image.open(io.BytesIO(image_bytes)).convert('RGB').resize(IMG_SIZE)
    arr = np.array(img) / 255.0
    arr = np.expand_dims(arr, axis=0)

    model = get_model()
    score = float(model.predict(arr, verbose=0)[0][0])

    if score < 0.5:
        is_ai = True
        label = 'Image générée par IA'
        confidence = (1 - score) * 100
    else:
        is_ai = False
        label = 'Image réelle'
        confidence = score * 100

    return {'label': label, 'confidence': round(confidence, 1), 'is_ai': is_ai, 'raw_score': score}
