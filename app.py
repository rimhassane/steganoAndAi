
import os
import json
import base64
from datetime import datetime

from flask import Flask, render_template, redirect, url_for, flash, request, send_from_directory, jsonify
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from werkzeug.exceptions import RequestEntityTooLarge
from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField, FileField, BooleanField, TextAreaField, IntegerField, SelectField
from wtforms.validators import InputRequired, Length, Email, EqualTo, Optional, NumberRange
from flask_login import LoginManager, login_user, login_required, current_user, logout_user
from werkzeug.utils import secure_filename

from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.exceptions import InvalidSignature

from stegano import lsb
from PIL import Image
import io

from models import db, User, SignedImage
from config import Config
from ai_model import predict_ai_image
import stego_service

import numpy as np

ALLOWED_EXTS = {'png', 'jpg', 'jpeg'}
ALLOWED_MIMES = {'image/png', 'image/jpeg'}


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTS


app = Flask(__name__)
app.config.from_object(Config)

# Serializer pour tokens (confirmations d'email)
ts = URLSafeTimedSerializer(app.config['SECRET_KEY'])

def generate_confirmation_token(email: str) -> str:
    return ts.dumps(email, salt='email-confirm-salt')

def confirm_token(token: str, expiration=3600):
    try:
        email = ts.loads(token, salt='email-confirm-salt', max_age=expiration)
    except SignatureExpired:
        return None
    except BadSignature:
        return None
    return email

# dossier pour uploads
UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), 'static', 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

db.init_app(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'


class RegisterForm(FlaskForm):
    username = StringField('Nom d\'utilisateur', validators=[InputRequired(), Length(min=3, max=80)])
    email = StringField('Email', validators=[InputRequired(), Email()])
    password = PasswordField('Mot de passe', validators=[InputRequired(), Length(min=6)])
    confirm = PasswordField('Confirmer mot de passe', validators=[InputRequired(), EqualTo('password')])
    organization = StringField('Organisation (optionnel)', validators=[Optional(), Length(max=200)])
    contribute = BooleanField("Je consens à ce que mes images signées puissent être utilisées pour l'entraînement du modèle")
    submit = SubmitField('S\'inscrire')


class LoginForm(FlaskForm):
    username = StringField('Nom d\'utilisateur', validators=[InputRequired()])
    password = PasswordField('Mot de passe', validators=[InputRequired()])
    remember = BooleanField('Se souvenir de moi')
    submit = SubmitField('Se connecter')


class UploadForm(FlaskForm):
    file = FileField('Image', validators=[InputRequired()])
    # il s'agit du mot de passe DU COMPTE : c'est lui qui a chiffré la clé privée RSA à l'inscription,
    # il ne peut donc pas être généré ni remplacé, sous peine de rendre la clé privée indéchiffrable
    extra_password = PasswordField('Votre mot de passe de connexion')
    submit = SubmitField('Envoyer')


class ContributionForm(FlaskForm):
    contribute = BooleanField("Je consens à partager mes images pour l'entraînement")
    submit = SubmitField('Enregistrer')


class HideMessageForm(FlaskForm):
    # messages explicites en français : ils sont affichés tels quels à l'utilisateur
    # (les libellés par défaut de WTForms sont en anglais)
    file = FileField('Image', validators=[InputRequired(message='Sélectionnez une image.')])
    message = TextAreaField('Message à cacher', validators=[
        InputRequired(message='Saisissez le message à cacher.'),
        Length(max=2000, message='Le message ne peut pas dépasser 2000 caractères.'),
    ])
    n = IntegerField('Facteur de redondance (N)', validators=[
        InputRequired(message='Indiquez un facteur de redondance.'),
        NumberRange(min=1, max=255, message='Le facteur N doit être compris entre 1 et 255.'),
    ], default=1)
    use_encryption = BooleanField('Chiffrer le message avant de le cacher')
    algo = SelectField('Algorithme', choices=[('AES', 'AES (mot de passe)'), ('RSA', 'RSA (clé publique/privée)')])
    key = StringField('Clé (laisser vide pour génération automatique)', validators=[Optional()])
    submit = SubmitField('Encoder')


class RevealMessageForm(FlaskForm):
    file = FileField('Image', validators=[InputRequired(message='Sélectionnez une image.')])
    key = StringField('Clé de déchiffrement (si le message est chiffré)', validators=[Optional()])
    submit = SubmitField('Décoder')


class CompareForm(FlaskForm):
    file = FileField('Image', validators=[InputRequired(message='Sélectionnez une image.')])
    message = TextAreaField('Message à tester', validators=[
        InputRequired(message='Saisissez le message servant au test.'),
        Length(max=2000, message='Le message ne peut pas dépasser 2000 caractères.'),
    ])
    # saisie libre : l'utilisateur choisit les facteurs à comparer (ex. « 1, 4, 7 »),
    # au lieu de subir un 1/2/3 imposé. La valeur par défaut ne fait que pré-remplir le champ.
    facteurs = StringField('Facteurs N à comparer',
                           validators=[InputRequired(message='Indiquez au moins un facteur N à comparer.')],
                           default=lambda: ', '.join(str(n) for n in stego_service.COMPARER_FACTEURS_N))
    submit = SubmitField('Comparer')


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


def generate_rsa_keys():
    """Génère une paire RSA (privé/public) et renvoie PEMs."""
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()

    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption()  # we'll encrypt later with password
    )

    public_pem = public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return private_pem, public_pem


def encrypt_private_key_with_password(private_pem: bytes, password: str) -> bytes:
    """Chiffre la clé privée PEM avec le mot de passe fourni (BestAvailableEncryption)."""
    # re-serialize using BestAvailableEncryption
    private_key = serialization.load_pem_private_key(private_pem, password=None)
    return private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.BestAvailableEncryption(password.encode())
    )


def load_private_key_from_encrypted(encrypted_pem: bytes, password: str):
    return serialization.load_pem_private_key(encrypted_pem, password=password.encode())


def sign_image_bytes(private_key, image_bytes: bytes) -> bytes:
    digest = hashes.Hash(hashes.SHA256())
    digest.update(image_bytes)
    h = digest.finalize()
    signature = private_key.sign(
        h,
        padding.PSS(
            mgf=padding.MGF1(hashes.SHA256()),
            salt_length=padding.PSS.MAX_LENGTH
        ),
        hashes.SHA256()
    )
    return signature


def verify_signature_with_public(public_pem: bytes, image_bytes: bytes, signature: bytes) -> bool:
    public_key = serialization.load_pem_public_key(public_pem)
    digest = hashes.Hash(hashes.SHA256())
    digest.update(image_bytes)
    h = digest.finalize()
    try:
        public_key.verify(
            signature,
            h,
            padding.PSS(
                mgf=padding.MGF1(hashes.SHA256()),
                salt_length=padding.PSS.MAX_LENGTH
            ),
            hashes.SHA256()
        )
        return True
    except InvalidSignature:
        return False


def hide_payload_in_image(pil_image: Image.Image, payload: str) -> Image.Image:
    # stegano accepts a path or PIL.Image?
    # We'll save to a bytes buffer first and use lsb.hide with path
    tmp_path = os.path.join(app.config['UPLOAD_FOLDER'], '__tmp_for_hide.png')
    pil_image.save(tmp_path, format='PNG')
    secret = lsb.hide(tmp_path, payload)
    # secret is a PIL.Image
    os.remove(tmp_path)
    return secret


def normalize_image_for_signing(pil_image: Image.Image) -> bytes:
    """Normalise l'image en mettant à zéro le LSB de chaque canal pour obtenir une représentation stable.

    Les algorithmes LSB modifient les bits de poids faible — en signant la version avec LSB=0,
    la vérification reste possible après insertion d'un payload LSB.
    """
    img = pil_image.convert('RGBA')
    arr = np.array(img)
    # Clear the least significant bit for each channel
    arr = (arr & 0xFE).astype(np.uint8)
    # Convert back
    normalized = Image.fromarray(arr, mode='RGBA')
    buf = io.BytesIO()
    normalized.save(buf, format='PNG')
    return buf.getvalue()


def reveal_payload_from_file(path: str) -> str | None:
    try:
        hidden = lsb.reveal(path)
        return hidden
    except Exception:
        return None


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    form = RegisterForm()
    if form.validate_on_submit():
        try:
            existing = User.query.filter((User.username == form.username.data) | (User.email == form.email.data)).first()
            if existing:
                flash('Nom d\'utilisateur ou e-mail déjà utilisé', 'warning')
                return redirect(url_for('register'))

            # Génération clefs RSA
            private_pem, public_pem = generate_rsa_keys()

            # Chiffrement de la clé privée avec le mot de passe du user
            encrypted_private = encrypt_private_key_with_password(private_pem, form.password.data)

            user = User(
                username=form.username.data,
                email=form.email.data,
                public_key=public_pem.decode('utf-8'),
                private_key_encrypted=encrypted_private,
                organization=form.organization.data if hasattr(form, 'organization') else None,
                is_contributor=bool(getattr(form, 'contribute', False))
            )
            if getattr(form, 'contribute', False):
                user.consent_timestamp = datetime.utcnow()
            user.set_password(form.password.data)
            db.session.add(user)
            db.session.commit()
            # Générer token de confirmation d'email (placeholder d'envoi)
            token = generate_confirmation_token(user.email)
            confirm_url = url_for('confirm_email', token=token, _external=True)
            # Ici on enverrait un email via un service réel ; pour le prototype on affiche le lien en flash
            flash('Compte créé — paire de clés RSA générée. Un lien de confirmation a été créé (voir console).', 'success')
            print(f'[CONFIRMATION LINK] {confirm_url}')
            return redirect(url_for('login'))
        except Exception as e:
            import traceback
            traceback.print_exc()
            flash('Une erreur est survenue lors de la création du compte. Voir la console pour le détail.', 'danger')
            return redirect(url_for('register'))

    return render_template('register.html', form=form)


@app.route('/login', methods=['GET', 'POST'])
def login():
    form = LoginForm()
    if form.validate_on_submit():
        try:
            user = User.query.filter_by(username=form.username.data).first()
            if user and user.check_password(form.password.data):
                login_user(user, remember=bool(getattr(form, 'remember', False)))
                flash('Connecté avec succès.', 'success')
                return redirect(url_for('dashboard'))
            flash('Identifiants invalides', 'danger')
        except Exception as e:
            print(f'[LOGIN ERROR] {e}')
            flash('Erreur lors de la connexion — réessayez plus tard.', 'danger')
    return render_template('login.html', form=form)


@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Déconnecté', 'info')
    return redirect(url_for('index'))


@app.route('/confirm/<token>')
def confirm_email(token):
    email = confirm_token(token)
    if not email:
        flash('Le lien de confirmation est invalide ou expiré.', 'danger')
        return redirect(url_for('index'))
    user = User.query.filter_by(email=email).first()
    if not user:
        flash('Utilisateur introuvable pour ce lien.', 'warning')
        return redirect(url_for('index'))
    if user.email_confirmed:
        flash('Adresse e-mail déjà confirmée.', 'info')
        return redirect(url_for('login'))
    user.email_confirmed = True
    user.email_confirmed_at = datetime.utcnow()
    db.session.commit()
    flash('Adresse e-mail confirmée — merci.', 'success')
    return redirect(url_for('login'))


@app.route('/dashboard')
@login_required
def dashboard():
    images = SignedImage.query.filter_by(user_id=current_user.id).order_by(SignedImage.timestamp.desc()).all()
    return render_template('dashboard.html', images=images)


@app.route('/contribute', methods=['GET', 'POST'])
@login_required
def contribute():
    form = ContributionForm()
    images = SignedImage.query.filter_by(user_id=current_user.id).order_by(SignedImage.timestamp.desc()).all()
    if form.validate_on_submit():
        current_user.is_contributor = bool(form.contribute.data)
        if current_user.is_contributor and not current_user.consent_timestamp:
            current_user.consent_timestamp = datetime.utcnow()
        if not current_user.is_contributor:
            current_user.consent_timestamp = None
        db.session.commit()
        flash('Préférences de contribution mises à jour.', 'success')
        return redirect(url_for('contribute'))
    # prefill
    form.contribute.data = current_user.is_contributor
    return render_template('contribute.html', form=form, images=images)


@app.route('/manage-sharing', methods=['POST'])
@login_required
def manage_sharing():
    # Iterate user's images and update shared_for_training according to checkboxes
    images = SignedImage.query.filter_by(user_id=current_user.id).all()
    for img in images:
        key = f'shared_{img.id}'
        img.shared_for_training = key in request.form
    db.session.commit()
    flash('Paramètres de partage mis à jour.', 'success')
    return redirect(url_for('contribute'))


@app.route('/sign-image', methods=['GET', 'POST'])
@login_required
def sign_image():
    form = UploadForm()
    if form.validate_on_submit():
        file = request.files.get('file')
        if not file or file.filename == '':
            flash('Aucun fichier sélectionné.', 'warning')
            return redirect(request.url)
        if not allowed_file(file.filename) or file.mimetype not in ALLOWED_MIMES:
            flash('Type de fichier non autorisé. Seuls PNG/JPG/JPEG acceptés.', 'warning')
            return redirect(request.url)

        # On a besoin du mot de passe pour déchiffrer la clé privée
        password = form.extra_password.data
        if not password:
            flash('Vous devez fournir votre mot de passe pour déchiffrer votre clé privée et signer.', 'warning')
            return redirect(request.url)

        try:
            private_key = load_private_key_from_encrypted(current_user.private_key_encrypted, password)
        except Exception:
            # message orienté action : on précise QUEL mot de passe est attendu, la confusion
            # avec une éventuelle "clé de signature" étant la cause d'erreur la plus fréquente
            flash("Mot de passe incorrect. Saisissez le mot de passe de votre compte "
                  "(celui de la connexion) : c'est lui qui protège votre clé privée.", 'danger')
            return redirect(request.url)

        filename = secure_filename(file.filename)
        # Read image bytes
        data = file.read()

        # Prépare PIL et version normalisée (LSB cleared) pour signer
        pil_original = Image.open(io.BytesIO(data)).convert('RGBA')
        normalized_bytes = normalize_image_for_signing(pil_original)

        # Sign the normalized image bytes so verification survives LSB hiding
        signature = sign_image_bytes(private_key, normalized_bytes)
        signature_b64 = base64.b64encode(signature).decode('utf-8')

        # Prepare payload to hide: username + timestamp + signature
        payload = json.dumps({'username': current_user.username, 'timestamp': datetime.utcnow().isoformat(), 'signature': signature_b64}, ensure_ascii=False)

        # Load image as PIL and embed payload
        pil = pil_original
        secret_img = hide_payload_in_image(pil, payload)

        safe_name = f"{current_user.username}_{int(datetime.utcnow().timestamp())}_{filename}"
        out_path = os.path.join(app.config['UPLOAD_FOLDER'], safe_name)
        secret_img.save(out_path)

        # Store DB record
        record = SignedImage(user_id=current_user.id, filename=safe_name, signature=signature_b64)
        db.session.add(record)
        db.session.commit()

        flash('Image signée avec succès — watermark invisible appliqué. Téléchargement prêt.', 'success')
        return redirect(url_for('dashboard'))

    return render_template('sign-image.html', form=form)


@app.route('/uploads/<path:filename>')
@login_required
def uploaded_file(filename):
    try:
        return send_from_directory(app.config['UPLOAD_FOLDER'], filename)
    except Exception:
        flash('Impossible de récupérer le fichier.', 'danger')
        return redirect(url_for('dashboard'))


@app.route('/verify-image', methods=['GET', 'POST'])
@login_required
def verify_image():
    form = UploadForm()
    result = None
    if form.validate_on_submit():
        file = request.files.get('file')
        if not file:
            flash('Aucun fichier', 'warning')
            return redirect(request.url)
        if not allowed_file(file.filename) or file.mimetype not in ALLOWED_MIMES:
            flash('Type de fichier non autorisé.', 'warning')
            return redirect(request.url)

        filename = secure_filename(file.filename)
        temp_path = os.path.join(app.config['UPLOAD_FOLDER'], '__tmp_verify_' + filename)
        file.save(temp_path)

        hidden = reveal_payload_from_file(temp_path)

        if not hidden:
            result = {'ok': False, 'message': 'Aucune signature détectée dans l\'image.'}
            # cleanup temporary file
            try:
                os.remove(temp_path)
            except Exception:
                pass
        else:
            try:
                payload = json.loads(hidden)
                username = payload.get('username')
                sig_b64 = payload.get('signature')
                # get corresponding user
                user = User.query.filter_by(username=username).first()
                if not user:
                    result = {'ok': False, 'message': f"Utilisateur {username} inconnu dans la base de données.", 'payload': payload}
                else:
                    # For verification: compute normalized bytes (LSB cleared) from the file saved above.
                    with open(temp_path, 'rb') as fh:
                        saved_bytes = fh.read()
                    pil_to_check = Image.open(io.BytesIO(saved_bytes)).convert('RGBA')
                    normalized_check = normalize_image_for_signing(pil_to_check)
                    signature = base64.b64decode(sig_b64)
                    ok = verify_signature_with_public(user.public_key.encode('utf-8'), normalized_check, signature)
                    if ok:
                        ts = payload.get('timestamp')
                        result = {'ok': True, 'message': f"✓ Authentique par @{username} — signé {ts}", 'payload': payload}
                    else:
                        result = {'ok': False, 'message': '✗ Signature invalide ou image modifiée.', 'payload': payload}
            except Exception as e:
                result = {'ok': False, 'message': 'Erreur lors de l\'analyse de la signature.'}
            finally:
                try:
                    os.remove(temp_path)
                except Exception:
                    pass

    return render_template('verify-image.html', form=form, result=result)


@app.route('/detect-ai', methods=['GET', 'POST'])
@login_required
def detect_ai():
    form = UploadForm()
    result = None
    if form.validate_on_submit():
        file = request.files.get('file')
        if not file:
            flash('Aucun fichier soumis', 'warning')
            return redirect(request.url)
        if not allowed_file(file.filename) or file.mimetype not in ALLOWED_MIMES:
            flash('Type de fichier non autorisé.', 'warning')
            return redirect(request.url)
        data = file.read()
        try:
            result = predict_ai_image(data)
        except FileNotFoundError as e:
            flash(str(e), 'danger')
        except Exception as e:
            import traceback
            traceback.print_exc()
            flash("Erreur lors de l'analyse de l'image par le modèle IA.", 'danger')

    return render_template('detect-ai.html', form=form, result=result)


def _est_requete_ajax() -> bool:
    """Vrai si le formulaire a été soumis en arrière-plan par app.js plutôt que par le navigateur.

    Permet de servir les deux chemins avec le même code : fragment HTML pour l'AJAX (la page
    n'est pas rechargée), page complète sinon (JavaScript désactivé -> l'application reste utilisable).
    """
    return request.headers.get('X-Requested-With') == 'fetch'


def _reponse_ajax(html: str, ok: bool = True):
    """Réponse standard des soumissions en arrière-plan : { ok, html }.

    "ok" indique à app.js s'il doit remplacer le formulaire par le résultat (succès)
    ou seulement afficher le fragment dans la zone de message (erreur).
    """
    return jsonify({'ok': ok, 'html': html})


def _erreur_fragment(message: str):
    """Erreur renvoyée sous forme de fragment HTML, affichée sans recharger la page."""
    return _reponse_ajax(render_template('partials/alerte.html', message=message, categorie='danger'), ok=False)


@app.route('/hide-message', methods=['GET', 'POST'])
@login_required
def hide_message_route():
    form = HideMessageForm()
    resultat = None
    ajax = _est_requete_ajax()

    if form.validate_on_submit():
        file = request.files.get('file')
        erreur = None

        if not file or file.filename == '':
            erreur = 'Aucun fichier sélectionné.'
        elif not allowed_file(file.filename) or file.mimetype not in ALLOWED_MIMES:
            erreur = 'Type de fichier non autorisé. Seuls PNG/JPG/JPEG acceptés.'
        else:
            try:
                pil_image = Image.open(io.BytesIO(file.read()))
                image_resultat, extra = stego_service.encode(
                    pil_image, form.message.data,
                    use_encryption=form.use_encryption.data,
                    algo=form.algo.data,
                    key=form.key.data or '',
                    n=form.n.data,
                )
                safe_name = f"{current_user.username}_msg_{int(datetime.utcnow().timestamp())}.png"
                image_resultat.save(os.path.join(app.config['UPLOAD_FOLDER'], safe_name), format='PNG')
                resultat = {'filename': safe_name, **extra}
                # pas de flash ici : l'écran de résultat annonce déjà le succès, un bandeau en plus
                # ne ferait que dupliquer l'information au-dessus du bouton de téléchargement
            except ValueError as e:
                erreur = str(e)

        if erreur:
            if ajax:
                return _erreur_fragment(erreur)
            flash(erreur, 'danger')
        elif ajax:
            # seul l'écran de résultat est renvoyé : app.js remplace le formulaire par ce fragment
            return _reponse_ajax(render_template('partials/resultat_cacher.html', resultat=resultat))

    elif ajax and request.method == 'POST':
        # échec de validation WTForms (message vide, N hors bornes, jeton CSRF expiré…)
        premier = next((msg for erreurs in form.errors.values() for msg in erreurs), 'Formulaire invalide.')
        return _erreur_fragment(premier)

    return render_template('hide-message.html', form=form, resultat=resultat)


@app.route('/reveal-message', methods=['GET', 'POST'])
@login_required
def reveal_message_route():
    form = RevealMessageForm()
    resultat = None
    ajax = _est_requete_ajax()

    if form.validate_on_submit():
        file = request.files.get('file')

        if not file or file.filename == '':
            resultat = {'ok': False, 'message': 'Aucun fichier sélectionné.'}
        elif not allowed_file(file.filename) or file.mimetype not in ALLOWED_MIMES:
            resultat = {'ok': False, 'message': 'Type de fichier non autorisé. Seuls PNG/JPG/JPEG acceptés.'}
        else:
            try:
                pil_image = Image.open(io.BytesIO(file.read()))
                message = stego_service.decode(pil_image, form.key.data or '')
                resultat = {'ok': True, 'message': message}
            except ValueError as e:
                resultat = {'ok': False, 'message': str(e)}

        if ajax:
            # succès comme échec sont rendus par le même fragment, inséré sous le formulaire :
            # ok=False évite que le formulaire soit remplacé, l'utilisateur peut corriger sa clé
            return _reponse_ajax(render_template('partials/resultat_reveler.html', resultat=resultat),
                                 ok=False)

    elif ajax and request.method == 'POST':
        premier = next((msg for erreurs in form.errors.values() for msg in erreurs), 'Formulaire invalide.')
        return _erreur_fragment(premier)

    return render_template('reveal-message.html', form=form, resultat=resultat)


@app.route('/compare-redondance', methods=['GET', 'POST'])
@login_required
def compare_redondance_route():
    form = CompareForm()
    resultat = None
    ajax = _est_requete_ajax()

    if form.validate_on_submit():
        file = request.files.get('file')
        erreur = None

        if not file or file.filename == '':
            erreur = 'Aucun fichier sélectionné.'
        elif not allowed_file(file.filename) or file.mimetype not in ALLOWED_MIMES:
            erreur = 'Type de fichier non autorisé. Seuls PNG/JPG/JPEG acceptés.'
        else:
            try:
                # la saisie des facteurs est validée avant tout traitement : un « 1, 4, abc »
                # doit produire un message clair, pas une erreur générique en fin de calcul
                facteurs = stego_service.analyser_facteurs(form.facteurs.data)
                pil_image = Image.open(io.BytesIO(file.read()))
                resultat = stego_service.executer_comparaison(pil_image, form.message.data, facteurs=facteurs)
            except ValueError as e:
                erreur = str(e)
            except Exception:
                import traceback
                traceback.print_exc()
                erreur = 'Erreur lors de la comparaison.'

        if erreur:
            if ajax:
                return _erreur_fragment(erreur)
            flash(erreur, 'danger')
        elif ajax:
            return _reponse_ajax(render_template('partials/resultat_comparer.html', resultat=resultat), ok=False)

    elif ajax and request.method == 'POST':
        premier = next((msg for erreurs in form.errors.values() for msg in erreurs), 'Formulaire invalide.')
        return _erreur_fragment(premier)

    return render_template('compare-redondance.html', form=form, resultat=resultat)


@app.cli.command('init-db')
def init_db():
    """Commande d'initialisation de la base (flask init-db)."""
    with app.app_context():
        db.create_all()
        print('DB initialisée')


if __name__ == '__main__':
    # Mode debug local
    with app.app_context():
        db.create_all()
    app.run(debug=True)


@app.errorhandler(RequestEntityTooLarge)
def handle_file_too_large(e):
    flash('Le fichier est trop volumineux (max 10MB).', 'danger')
    return redirect(request.url)
