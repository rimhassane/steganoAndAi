import os
import sys
import tensorflow as tf
import numpy as np
from PIL import Image

IMG_EXTENSIONS = (".png", ".jpg", ".jpeg", ".bmp", ".webp")

FOLDER = os.path.dirname(os.path.abspath(__file__))

MODELS = [
    ("Original", "ai_detector_final.keras"),
    ("Fine-tune", "ai_detector_finetuned.keras"),
    ("Combine", "ai_detector_combined.keras"),
]

print("Chargement des modeles...")
loaded_models = []
for name, fname in MODELS:
    path = os.path.join(FOLDER, fname)
    if os.path.isfile(path):
        loaded_models.append((name, tf.keras.models.load_model(path)))
    else:
        print(f"  (ignore) {fname} introuvable")
print("Modeles charges.\n")


def predict(model, image_path):
    img = Image.open(image_path).convert("RGB").resize((128, 128))
    img_array = np.array(img) / 255.0
    img_array = np.expand_dims(img_array, axis=0)
    score = model.predict(img_array, verbose=0)[0][0]
    if score < 0.5:
        return "AI (FAKE)", (1 - score) * 100
    else:
        return "REELLE", score * 100


def main():
    images = sorted(
        f for f in os.listdir(FOLDER)
        if f.lower().endswith(IMG_EXTENSIONS)
    )

    if not images:
        print("Aucune image trouvee dans le dossier.")
        return

    rows = []
    for fname in images:
        path = os.path.join(FOLDER, fname)
        results = []
        for name, model in loaded_models:
            label, conf = predict(model, path)
            results.append((name, label, conf))
        labels = {r[1] for r in results}
        accord = "OK" if len(labels) == 1 else "DIFFERENT"
        rows.append((fname, results, accord))

    # Affichage tableau
    col_width = 20
    header = f"{'Image':<20}"
    for name, _ in loaded_models:
        header += f" {name:<{col_width}}"
    header += " Accord"
    print(header)
    print("-" * len(header))
    for fname, results, accord in rows:
        line = f"{fname:<20}"
        for name, label, conf in results:
            line += f" {label + ' ' + f'{conf:.1f}%':<{col_width}}"
        line += f" {accord}"
        print(line)

    nb_diff = sum(1 for r in rows if r[-1] == "DIFFERENT")
    print(f"\n{nb_diff} / {len(rows)} image(s) ou les modeles ne sont pas tous d'accord.")


if __name__ == "__main__":
    main()
