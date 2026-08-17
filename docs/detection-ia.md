# Détection d'images générées par IA (modèle CNN)

> Documentation technique du module « Détecter IA ».
> Pour l'installation et le démarrage, voir le [README](../README.md).

## Architecture du CNN

Le modèle utilise une architecture **Convolutional Neural Network** optimisée pour la
classification binaire (IA vs. réel) :

- **Couches de convolution (Conv2D)** : extraction des caractéristiques visuelles avec filtres multiples
- **Couches de pooling (MaxPooling2D)** : réduction de la dimensionnalité et extraction des features dominantes
- **Couches dense (Dense)** : classification finale avec activation softmax ou sigmoid
- **Dropout & BatchNorm** : régularisation pour éviter l'overfitting
- **Optimiseur** : Adam avec learning rate adaptatif
- **Loss function** : Binary Crossentropy ou Categorical Crossentropy selon la configuration

## Données d'entraînement (dataset CIFAKE)

- **Dataset** : CIFAKE — 100k images équilibrées (50 % réelles, 50 % générées par IA)
- **Source** : https://www.kaggle.com/datasets/birdy654/cifake-real-and-ai-generated-synthetic-images
- **Classes** :
  - REAL : images authentiques (provenance diverse)
  - FAKE : images générées par modèles IA (StyleGAN, DALL-E, etc.)
- **Split** : 70 % entraînement, 15 % validation, 15 % test
- **Preprocessing** : normalisation (0-1), augmentation de données (rotation, flip, zoom)

## Performance

- **Accuracy** : ~95 % en validation
- **Precision / Recall** : équilibré pour minimiser faux positifs et faux négatifs
- **Temps d'inférence** : ~200-300 ms par image (CPU), ~50 ms (GPU)
- **Taille du modèle** : ~78 Mo (fichier `.keras`)

## Intégration dans la plateforme

- Le modèle provient du projet `ai_detector/` (entraînement TensorFlow/Keras sur CIFAKE).
- Le fichier de poids `ai_detector.keras` doit être présent **à la racine du projet**.
- `ai_model.py` charge le modèle une seule fois en mémoire (lazy loading) au premier appel de
  `/detect-ai`, puis réutilise l'instance pour les requêtes suivantes.
- Le chemin peut être surchargé via la variable d'environnement `AI_DETECTOR_MODEL_PATH`.
- Les images sont redimensionnées en **128×128** avant inférence (voir `IMG_SIZE` dans `ai_model.py`).

### Convention de sortie

| Score | Interprétation |
|---|---|
| `< 0.5` | Image générée par IA (FAKE) |
| `>= 0.5` | Image réelle (REAL) |

La confiance affichée est `(1 - score) × 100` pour une image IA, `score × 100` pour une image réelle.

## Entraînement et ré-entraînement

Les scripts se trouvent dans `ai_detector/` :

| Script | Rôle |
|---|---|
| `download_dataset.py` | Télécharge le dataset CIFAKE |
| `train.py` | Entraîne le modèle et produit le fichier `.keras` |
| `compare_models.py` | Benchmark entre plusieurs modèles |
| `predict.py` | Test d'inférence en ligne de commande |

Pour ré-entraîner : lancer `train.py`, puis remplacer `ai_detector.keras` à la racine du projet.

## Diagrammes UML

Le dossier `ai_detector/` contient également les diagrammes du projet :
`class.puml`, `sequence.puml`, `usecase.puml` et `ai_detector_uml.mdj`.

## Contribution des utilisateurs

Les utilisateurs peuvent consentir à partager leurs images signées pour enrichir le jeu
d'entraînement, via la page `/contribute` :

- Une case « contribution » lors de l'inscription active l'opt-in et permet d'indiquer une organisation.
- Chaque image peut ensuite être marquée individuellement comme partageable (`shared_for_training`).
- Seules les images marquées, appartenant à des utilisateurs ayant consenti, sont exploitables.

En production, il faudrait ajouter l'anonymisation, la vérification légale du consentement et la
gestion des droits.
