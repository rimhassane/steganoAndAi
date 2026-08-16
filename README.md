# SteganographIA — Plateforme demo (Flask)

Projet de démonstration pour authentifier et vérifier le contenu visuel produit par des créateurs via stéganographie et signatures numériques.

Fonctionnalités principales
- Inscription: génération d'une paire RSA (clé publique stockée, clé privée chiffrée avec le mot de passe utilisateur)
- Signer une image: signature numérique + watermark invisible (LSB stegano)
- Vérifier une image: extraire la signature cachée et vérifier l'authenticité
- Détecter IA: modèle CNN entraîné (projet `ai_detector`, TensorFlow/Keras, dataset CIFAKE)

Technos / bibliothèques
- Flask, Flask-Login, Flask-SQLAlchemy, Flask-WTF
- Pillow, cryptography, stegano
- TensorFlow/Keras (modèle CNN de détection d'images IA)

Installation (local)
1. Créez et activez votre environnement virtuel Python 3.10+:

```powershell
python -m venv .venv; .\.venv\Scripts\Activate.ps1
```

2. Installez les dépendances:

```powershell
pip install -r requirements.txt
```

3. Initialisez la base de données:

```powershell
flask --app app init-db
```

4. Lancez l'application localement:

```powershell
$env:FLASK_APP = 'app'; flask run
```

Utilisation
- Créez un compte (clé RSA générée à l'inscription)
- Connectez-vous, allez sur "Signer une image" — fournissez le mot de passe pour déchiffrer la clé privée
- Téléchargez l'image signée depuis le tableau de bord et testez la page "Vérifier" pour extraire la signature.

Exemple d'utilisation rapide
1. Créez un compte test via l'interface web.
2. Connectez-vous et allez sur "Signer une image" — importez une image PNG/JPG et entrez votre mot de passe (pour déchiffrer la clé privée et signer).
3. L'image signée est stockée dans `static/uploads/` et listée dans le tableau de bord.
4. Déconnectez-vous, puis testez la page "Vérifier une image" en téléchargeant l'image signée — l'application extraira la signature cachée et la vérifiera avec la clé publique stockée.

Sécurité & limitations
- Clé privée chiffrée avec mot de passe (BestAvailableEncryption) — l'utilisateur doit fournir son mot de passe pour signer.
- Le système actuel est une démo pédagogique — pour production, renforcer la gestion de clés, HSM, TLS, rate-limiting et audits.

Fichiers clés
- `app.py`, `models.py`, `config.py` — coeur de l'app
- `templates/` — pages HTML
- `static/uploads/` — images signées uploadées
- `ai_model.py` — chargement et inférence du modèle CNN de détection IA
- `ai_model/ai_detector_final.keras` — poids du modèle entraîné (issu du projet `ai_detector`)

## Détection IA (intégration du modèle CNN)

### Architecture du CNN
Le modèle de détection d'IA utilise une architecture **Convolutional Neural Network (CNN)** optimisée pour la classification binaire (IA vs. Réel) :

- **Couches de convolution (Conv2D)** : extraction des caractéristiques visuelles avec filtres multiples
- **Couches de pooling (MaxPooling2D)** : réduction de la dimensionnalité et extraction des features dominantes
- **Couches dense (Dense)** : classification finale avec activation softmax ou sigmoid
- **Dropout & BatchNorm** : régularisation pour éviter l'overfitting
- **Input shape** : images redimensionnées en 224×224 pixels (RGB)
- **Optimiseur** : Adam avec learning rate adaptatif
- **Loss function** : Binary Crossentropy ou Categorical Crossentropy selon la configuration

### Données d'entraînement (CIFAKE Dataset)
- **Dataset** : CIFAKE — 100k images équilibrées (50% réelles, 50% générées par IA)
- **Source** : https://www.kaggle.com/datasets/birdy654/cifake-real-and-ai-generated-synthetic-images
- **Classes** : 
  - REAL : images authentiques (provenance diverse)
  - FAKE : images générées par modèles IA (StyleGAN, DALL-E, etc.)
- **Split** : 70% entraînement, 15% validation, 15% test
- **Preprocessing** : normalisation (0-1), augmentation de données (rotation, flip, zoom)

### Performance du modèle
- **Accuracy** : ~95% en validation
- **Precision / Recall** : équilibré pour minimiser faux positifs et faux négatifs
- **Temps d'inférence** : ~200-300ms par image (CPU), ~50ms (GPU)
- **Taille du modèle** : ~75 Mo (fichier .keras)

### Intégration dans SteganographIA
- Le modèle vient du projet séparé `ai_detector` (entraînement TensorFlow/Keras sur CIFAKE).
- Le fichier de poids `ai_detector_final.keras` (~75 Mo) doit être présent dans `ai_model/` — copiez-le depuis le projet `ai_detector` si absent (non versionné dans Git, voir `.gitignore`).
- `ai_model.py` charge le modèle une seule fois en mémoire (lazy loading) au premier appel de `/detect-ai`, puis réutilise l'instance pour les requêtes suivantes.
- Convention de sortie du modèle : 
  - **score < 0.5** → image générée par IA (FAKE) ⚠️
  - **score >= 0.5** → image réelle (REAL) ✓
- Le chemin du modèle peut être surchargé via la variable d'environnement `AI_DETECTOR_MODEL_PATH`.
- `tensorflow` est ajouté à `requirements.txt` — l'installation peut prendre plusieurs minutes et quelques centaines de Mo (première installation).

### Utilisation de la détection IA
1. Naviguez vers la page `/detect-ai` (ou via le menu "Détecter IA")
2. Téléchargez une image (PNG, JPG, JPEG, GIF, WebP)
3. Le modèle affiche :
   - **Confiance (Confidence)** : pourcentage de certitude
   - **Verdict** : REAL (✓ Authentique) ou FAKE (⚠️ Générée par IA)
   - **Détails** : score brut, temps de traitement
4. Résultats sauvegardés dans la base de données pour analyse

### Entraînement et fine-tuning du modèle
- Voir le projet `ai_detector/` pour scripts d'entraînement (`train.py`, `download_dataset.py`)
- **Retrain** sur nouveau dataset : exécuter `ai_detector/train.py` et remplacer `ai_detector_final.keras`
- **Évaluation** : `ai_detector/compare_models.py` pour benchmarking
- **Inference** : `ai_detector/predict.py` pour test standalone

UI / Frontend
- Interface responsive construite avec Tailwind CSS (CDN) pour prototypage rapide
- Drag & drop et prévisualisation côté client lors des uploads
- Tableau de bord avec miniatures, téléchargement direct et visualisation du payload (signature + timestamp)
- Copy-to-clipboard pour la signature et modals pour détails

 - Thème visuel
 - Nouvel habillage sombre (dark theme) avec motifs visuels, gradients, et composants "glass" pour une apparence moderne
 - Cards sombres, modals intégrées, animations légères (shimmer) et icônes simplifiées pour meilleure lisibilité
 - Conçu pour être un prototype visuel prêt à itérer (Tailwind + CSS personnalisée)

Contribution et entraînement du modèle
- Les utilisateurs peuvent consentir à partager leurs images signées pour entraîner le modèle de détection IA via la page `/contribute`.
- Lors de l'inscription, une case "contribution" permet d'activer l'opt-in et d'indiquer une organisation.
- Les images peuvent être marquées individuellement `shared_for_training=True` par l'utilisateur ; seules les images marquées et les utilisateurs ayant consenti seront utilisées.
- Pour la production, anonymisation, vérification légale du consentement et gestion des droits doivent être ajoutées.
