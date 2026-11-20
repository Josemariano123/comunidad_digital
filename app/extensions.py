# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: app/extensions.py
# EXTENSIONES COMPARTIDAS (se crean aqui y se activan en create_app)
# ==========================================================

from flask_login import LoginManager
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect

db = SQLAlchemy()
login_manager = LoginManager()
csrf = CSRFProtect()