# SteganographIA

Plateforme web (Flask) qui permet de **signer une image** pour prouver son origine,
de **détecter les images générées par IA**, et de **cacher un message secret** dans les pixels
avec redondance et chiffrement optionnels.

Projet pédagogique MBDS.

---

## Démarrage rapide

**Prérequis** : Python 3.10 ou plus récent.

### 1. Créer l'environnement virtuel

```powershell
python -m venv .venv
```

```powershell
.\.venv\Scripts\Activate.ps1
```

### 2. Installer les dépendances

```powershell
pip install -r requirements.txt
```

> L'installation prend plusieurs minutes : TensorFlow pèse environ 600 Mo.

### 3. Créer la base de données

```powershell
flask --app app init-db
```

### 4. Lancer l'application

```powershell
python app.py
```

Ouvrir **http://127.0.0.1:5000** dans le navigateur.

---

## Premiers pas

1. **Créer un compte** — une paire de clés RSA est générée automatiquement ; la clé privée est
   chiffrée avec votre mot de passe.
2. **Cacher un message** — choisissez une image PNG, tapez un message, réglez le facteur de
   redondance N, puis téléchargez l'image produite. Si vous activez le chiffrement sans fournir
   de clé, une clé est générée et affichée **une seule fois** : conservez-la.
3. **Révéler un message** — rechargez l'image et fournissez la clé si le message était chiffré.
   Le facteur N et l'algorithme sont retrouvés automatiquement dans l'image.

---

## Les 6 modules

| Module | Ce qu'il fait |
|---|---|
| Signer une image | Signature RSA + watermark invisible (LSB) prouvant l'auteur |
| Vérifier une image | Extrait la signature cachée et contrôle son authenticité |
| Détecter IA | Modèle CNN (dataset CIFAKE) estimant si l'image est générée par IA |
| Cacher un message | Dissimule un texte dans les pixels (LSB), avec redondance et AES/RSA optionnels |
| Révéler un message | Extrait le message caché, N et algorithme auto-détectés |
| Comparer la redondance | Mesure le compromis capacité / robustesse / PSNR pour les facteurs N choisis |

### À propos de la redondance (N)

Chaque octet du message est écrit **N fois** dans l'image. À la lecture, un **vote majoritaire**
entre les copies corrige les erreurs si une image a été altérée.

- **N = 1** : LSB classique, capacité maximale, aucune tolérance aux erreurs.
- **N = 3** : chaque octet est écrit 3 fois ; si une copie est corrompue, les 2 autres l'emportent.

Plus N est grand, plus le message résiste — mais moins il reste de place utile. C'est le compromis
que le module « Comparer » permet de mesurer.

> Un N **pair** (2, 4…) n'apporte quasiment rien : avec 2 copies dont une corrompue, le vote est à
> égalité et rien ne permet de trancher. Préférez un N impair.

---

## Configuration (`.env`)

Copier `.env.example` en `.env` et ajuster si besoin :

| Variable | Rôle | Défaut |
|---|---|---|
| `SECRET_KEY` | Clé de session Flask — **à changer** | `change_this...` |
| `DATABASE_URL` | Base de données | `sqlite:///steganograph.db` |
| `REDONDANCE_PAR_DEFAUT` | N pré-rempli dans le formulaire | `1` |
| `RSA_TAILLE_CLE_BITS` | Taille des clés RSA générées | `2048` |
| `COMPARER_CORRUPTION_POURCENTAGE` | % de pixels altérés lors du test de robustesse | `5` |
| `COMPARER_NB_ESSAIS` | Nombre de tirages moyennés par comparaison | `15` |
| `AI_DETECTOR_MODEL_PATH` | Chemin du modèle CNN | `ai_detector.keras` |

---

## Structure du projet

```
app.py                 Routes Flask et formulaires
models.py              Modèles de base de données (User, SignedImage)
config.py              Configuration Flask
ai_model.py            Chargement et inférence du modèle CNN

stego_layer.py         LSB : insertion, extraction, redondance, vote majoritaire, PSNR
crypto_layer.py        Chiffrement AES / RSA (indépendant de la stéganographie)
stego_service.py       Orchestration des deux couches + comparaison

templates/             Pages HTML (Jinja)
templates/partials/    Fragments réutilisables (illustrations, résultats, champs)
static/css/theme.css   Thème et composants (aucune dépendance externe)
static/js/app.js       Interactions : sidebar, upload, AJAX, modales
ai_detector/           Scripts d'entraînement du modèle et diagrammes UML
```

Les trois couches `stego_layer`, `crypto_layer` et `stego_service` sont **indépendantes** :
la couche stéganographique ignore si les octets qu'elle cache sont chiffrés ou non.

---

## Problèmes courants

**« Mot de passe incorrect » en signant une image**
C'est le mot de passe **de votre compte** qui est demandé : c'est lui qui chiffre votre clé privée
RSA. Il ne peut donc pas être généré ni remplacé.

**« Marqueur introuvable » en révélant un message**
L'image ne contient pas de message caché, ou elle a été réenregistrée en JPEG. Utilisez toujours
l'image **PNG** produite par la plateforme : un format avec perte détruit les bits de poids faible.

**« Modèle introuvable » sur la détection IA**
Le fichier `ai_detector.keras` (~78 Mo) doit être à la racine du projet.

**L'installation ou le premier chargement est très lent**
TensorFlow est volumineux et le modèle n'est chargé en mémoire qu'au premier appel de
« Détecter IA ». Les appels suivants sont rapides.

---

## Pour aller plus loin

- [Documentation du modèle de détection IA](docs/detection-ia.md) — architecture du CNN,
  dataset CIFAKE, performances et ré-entraînement.

## Limites connues

Prototype pédagogique. Pour une mise en production, il faudrait renforcer la gestion des clés
(HSM), activer HTTPS, ajouter une limitation de débit et un journal d'audit.
