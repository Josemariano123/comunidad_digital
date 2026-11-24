# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: app/models/user.py
# MODELO DE USUARIOS (compatible con la tabla "usuarios" existente)
#
# Roles:
#   visitante   -> consulta, busca y descarga
#   colaborador -> ademas sube y edita sus propios recursos
#   admin       -> modera, gestiona usuarios y supervisa el sistema
# ==========================================================

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db, login_manager
from app.models.base import utcnow

ROLE_ADMIN = "admin"
ROLE_COLLABORATOR = "colaborador"
ROLE_VISITOR = "visitante"

ROLES = (ROLE_VISITOR, ROLE_COLLABORATOR, ROLE_ADMIN)

ROLE_LABELS = {
    ROLE_ADMIN: "Administrador",
    ROLE_COLLABORATOR: "Colaborador",
    ROLE_VISITOR: "Visitante"
}


class User(UserMixin, db.Model):

    __tablename__ = "usuarios"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default=ROLE_VISITOR)
    created_at = db.Column(db.DateTime, default=utcnow)

    # Datos del perfil (modelo E-R del proyecto)
    name = db.Column(db.String(80))
    email = db.Column(db.String(120), unique=True)

    # 1 = cuenta activa, 0 = dada de baja (no puede iniciar sesion)
    active = db.Column(db.Integer, nullable=False, default=1)
    
    # ---- PROTECCION: Solo "admin" puede ser administrador ----
    @db.validates('role')
    def validate_role(self, key, value):
        if value == ROLE_ADMIN and self.username != "admin":
            raise ValueError("❌ No se puede asignar el rol de Administrador a otros usuarios")
        return value

    # ---- Contrasena (siempre cifrada, nunca en texto plano) ----

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    # ---- Estado y permisos ----

    @property
    def is_active(self):
        """Flask-Login: una cuenta dada de baja pierde la sesion al instante."""
        return bool(self.active)

    @property
    def is_admin(self):
        return self.role == ROLE_ADMIN

    @property
    def can_upload(self):
        return self.role in (ROLE_ADMIN, ROLE_COLLABORATOR)

    @property
    def role_label(self):
        return ROLE_LABELS.get(self.role, self.role)

    @property
    def display_name(self):
        return self.name or self.username

    # ---- Busquedas ----

    @classmethod
    def get_by_username(cls, username):
        """Busca por nombre de usuario (sin distinguir mayusculas)."""
        if not username:
            return None
        return cls.query.filter_by(username=username.strip().lower()).first()

    @classmethod
    def get_by_email(cls, email):
        if not email:
            return None
        return cls.query.filter_by(email=email.strip().lower()).first()

    def __repr__(self):
        return f"<User {self.username} ({self.role})>"


@login_manager.user_loader
def load_user(user_id):
    """Flask-Login llama a esta funcion en cada peticion para recuperar al usuario."""
    try:
        return db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None