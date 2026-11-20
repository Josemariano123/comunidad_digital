# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: app/models/user.py
# MODELO DE USUARIOS (compatible con la tabla "usuarios" existente)
# ==========================================================

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db, login_manager
from app.models.base import utcnow

ROLE_ADMIN = "admin"
ROLE_COLLABORATOR = "colaborador"
ROLE_VISITOR = "visitante"


class User(UserMixin, db.Model):

    __tablename__ = "usuarios"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default=ROLE_COLLABORATOR)
    created_at = db.Column(db.DateTime, default=utcnow)

    # ---- Contrasena (siempre cifrada, nunca en texto plano) ----

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    # ---- Roles ----

    @property
    def is_admin(self):
        return self.role == ROLE_ADMIN

    # ---- Busquedas ----

    @classmethod
    def get_by_username(cls, username):
        """Busca por nombre de usuario (sin distinguir mayusculas)."""
        if not username:
            return None
        return cls.query.filter_by(username=username.strip().lower()).first()

    def __repr__(self):
        return f"<User {self.username} ({self.role})>"


@login_manager.user_loader
def load_user(user_id):
    """Flask-Login llama a esta funcion en cada peticion para recuperar al usuario."""
    try:
        return db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None