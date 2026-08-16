import os
from datetime import timedelta

# Configuration centralisée pour Flask
class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'change-this-secret-key'
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or 'sqlite:///steganograph.db'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # Taille maximale upload 10 MB
    MAX_CONTENT_LENGTH = 10 * 1024 * 1024
    # Duree de session
    PERMANENT_SESSION_LIFETIME = timedelta(days=7)
