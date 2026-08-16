from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()


class User(UserMixin, db.Model):
    """Modèle utilisateur

    Champs essentiels :
    - username, email
    - password_hash (haché)
    - public_key (PEM) stockée en clair pour vérification
    - private_key_encrypted (PEM chiffrée avec le mot de passe utilisateur)
    """

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    public_key = db.Column(db.Text, nullable=False)
    private_key_encrypted = db.Column(db.LargeBinary, nullable=False)
    # Opt-in pour contribuer des images à l'entraînement des modèles
    is_contributor = db.Column(db.Boolean, default=False)
    organization = db.Column(db.String(200), nullable=True)
    consent_timestamp = db.Column(db.DateTime, nullable=True)
    # Email confirmation
    email_confirmed = db.Column(db.Boolean, default=False)
    email_confirmed_at = db.Column(db.DateTime, nullable=True)

    images = db.relationship('SignedImage', backref='user', lazy=True)

    def set_password(self, password: str):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)


class SignedImage(db.Model):
    """Représente une image signée par un utilisateur.

    - filename : nom dans uploads/
    - signature : texte/base64 de la signature
    - timestamp : date de signature
    - user_id : lien vers User
    """

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    filename = db.Column(db.String(200), nullable=False)
    signature = db.Column(db.Text, nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    # Si True, cette image peut être utilisée pour entraîner le modèle de détection IA
    shared_for_training = db.Column(db.Boolean, default=False)

    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'filename': self.filename,
            'signature': self.signature,
            'timestamp': self.timestamp.isoformat()
        }
