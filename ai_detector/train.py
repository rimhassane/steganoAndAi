# train.py
import os
import random

import tensorflow as tf
from tensorflow.keras import layers, models
import matplotlib.pyplot as plt

CIFAKE_PATH = "/kaggle/input/cifake-real-and-ai-generated-synthetic-images/train"

IMG_SIZE = (128, 128)
BATCH_SIZE = 32
EPOCHS = 10
VAL_SPLIT = 0.2
SEED = 42

def list_cifake(base_path):
    pairs = []
    for cls_name, label in [("REAL", 0), ("FAKE", 1)]:
        cls_dir = os.path.join(base_path, cls_name)
        if not os.path.isdir(cls_dir):
            cls_dir = os.path.join(base_path, cls_name.lower())
        if not os.path.isdir(cls_dir):
            raise FileNotFoundError(
                f"Dossier introuvable pour la classe '{cls_name}' dans {base_path}"
            )
        for fname in os.listdir(cls_dir):
            pairs.append((os.path.join(cls_dir, fname), label))
    return pairs


print("Indexation du dataset...")
cifake_pairs = list_cifake(CIFAKE_PATH)

print(f"  CIFAKE : {len(cifake_pairs)} images")

random.seed(SEED)
random.shuffle(cifake_pairs)

paths = [p for p, _ in cifake_pairs]
labels = [l for _, l in cifake_pairs]

print(f"  Total : {len(paths)} images")

split_idx = int(len(paths) * (1 - VAL_SPLIT))
train_paths, val_paths = paths[:split_idx], paths[split_idx:]
train_labels, val_labels = labels[:split_idx], labels[split_idx:]


def load_image(path, label):
    img = tf.io.read_file(path)
    img = tf.image.decode_image(img, channels=3, expand_animations=False)
    img.set_shape([None, None, 3])
    img = tf.image.resize(img, IMG_SIZE)
    img = img / 255.0
    return img, label


def make_dataset(paths_list, labels_list, training):
    ds = tf.data.Dataset.from_tensor_slices((paths_list, labels_list))
    ds = ds.map(load_image, num_parallel_calls=tf.data.AUTOTUNE)
    if training:
        ds = ds.shuffle(buffer_size=2000, seed=SEED)
    ds = ds.batch(BATCH_SIZE).prefetch(tf.data.AUTOTUNE)
    return ds


train_data = make_dataset(train_paths, train_labels, training=True)
val_data = make_dataset(val_paths, val_labels, training=False)

print("Classes : {'REAL/HUMAN': 0, 'FAKE/AI': 1}")
model = models.Sequential([
    layers.Conv2D(32, (3, 3), activation="relu", input_shape=(128, 128, 3)),
    layers.MaxPooling2D(2, 2),

    layers.Conv2D(64, (3, 3), activation="relu"),
    layers.MaxPooling2D(2, 2),

    layers.Conv2D(128, (3, 3), activation="relu"),
    layers.MaxPooling2D(2, 2),

    layers.Flatten(),
    layers.Dense(256, activation="relu"),
    layers.Dropout(0.5),
    layers.Dense(1, activation="sigmoid")
])

model.compile(
    optimizer="adam",
    loss="binary_crossentropy",
    metrics=["accuracy"]
)

model.summary()
print("\nEntraînement en cours...")
history = model.fit(
    train_data,
    validation_data=val_data,
    epochs=EPOCHS
)

model.save("ai_detector.keras")
print("\nModèle sauvegardé : ai_detector.keras ")

plt.plot(history.history["accuracy"], label="Train")
plt.plot(history.history["val_accuracy"], label="Validation")
plt.title("Accuracy par epoch")
plt.xlabel("Epoch")
plt.ylabel("Accuracy")
plt.legend()
plt.savefig("training_curve.png")
print("Courbe sauvegardée : training_curve.png ")
