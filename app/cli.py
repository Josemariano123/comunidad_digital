# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: app/cli.py
# COMANDOS DE TERMINAL
#
#   flask --app run create-admin NOMBRE
#
# Crea un administrador (o convierte en administrador a un usuario
# existente). Pide la contrasena sin mostrarla en pantalla.
# ==========================================================

import re

import click

from app.extensions import db
from app.models import ROLE_ADMIN, User


def register_cli(app):

    @app.cli.command("create-admin")
    @click.argument("username")
    @click.option("--password", default=None,
                  help="Contrasena (si no se indica, se pide de forma segura).")
    def create_admin(username, password):
        """Crea o promueve a un administrador."""

        username = username.strip().lower()

        if not re.fullmatch(r"[a-z0-9_.-]{3,30}", username):
            raise click.ClickException(
                "Usuario no valido: usa 3-30 caracteres (letras, numeros, . _ -)."
            )

        user = User.query.filter_by(username=username).first()

        if user:
            user.role = ROLE_ADMIN
            db.session.commit()
            click.echo(f"El usuario '{username}' ahora es administrador.")
            return

        if password is None:
            password = click.prompt(
                "Contrasena", hide_input=True, confirmation_prompt=True
            )

        if len(password) < 8:
            raise click.ClickException("La contrasena debe tener al menos 8 caracteres.")

        user = User(username=username, role=ROLE_ADMIN)
        user.set_password(password)

        db.session.add(user)
        db.session.commit()

        click.echo(f"Administrador '{username}' creado.")