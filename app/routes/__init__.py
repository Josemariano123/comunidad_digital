# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: app/__init__.py
# FABRICA DE LA APLICACION (create_app)
# ==========================================================

import atexit
import os

from flask import Flask, flash, jsonify, redirect, render_template, request, url_for
from flask_wtf.csrf import CSRFError
from werkzeug.middleware.proxy_fix import ProxyFix

from app.extensions import csrf, db, login_manager
from config import config


def create_app(config_name="default"):

    app = Flask(__name__)

    # ---- 1. Configuracion (nombre de entorno o clase de configuracion) ----

    if isinstance(config_name, str):
        cfg = config.get(config_name, config["default"])
    else:
        cfg = config_name

    app.config.from_object(cfg)

    if hasattr(cfg, "init_app"):
        cfg.init_app(app)

    # Detras de Render / Railway / Nginx: respeta IP real y https.
    if app.config.get("TRUST_PROXY"):
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

    # ---- 2. Carpetas necesarias ----

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    os.makedirs(os.path.dirname(app.config["DB_PATH"]), exist_ok=True)

    # ---- 3. Hilos y sincronizacion (Sistemas Operativos) ----

    from app.services.audit import AuditWorker
    from app.services.sync import UploadGate

    # Hilo de auditoria (productor/consumidor) y semaforo de subidas.
    audit_worker = AuditWorker(app, app.config["AUDIT_QUEUE_SIZE"])
    app.extensions["audit_worker"] = audit_worker
    app.extensions["upload_gate"] = UploadGate(app.config["UPLOAD_CONCURRENCY"])

    # Al apagar el proceso se vacia la cola para no perder eventos.
    atexit.register(audit_worker.shutdown)

    # ---- 3b. Extensiones ----

    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)

    login_manager.login_view = "auth.login"
    login_manager.login_message = "Inicia sesión para acceder a esta sección."
    login_manager.login_message_category = "info"

    @login_manager.unauthorized_handler
    def unauthorized():
        if request.path.startswith("/api/"):
            return jsonify({"error": "No autorizado. Inicia sesión."}), 401

        flash(login_manager.login_message, "info")
        return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))

    # ---- 4. Blueprints ----

    from app.routes.admin import admin_bp
    from app.routes.auth import auth_bp
    from app.routes.main import bp as main_bp
    from app.routes.upload import upload_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(upload_bp)
    app.register_blueprint(admin_bp)

    # ---- 5. Filtros, cabeceras, comandos y variables de plantilla ----

    from app.cli import register_cli
    from app.filters import register_filters
    from app.security import register_security_headers

    register_filters(app)
    register_security_headers(app)
    register_cli(app)

    @app.context_processor
    def inject_globals():
        return {
            "categories": app.config["CATEGORIES"],
            "max_upload_mb": app.config["MAX_UPLOAD_MB"],
            "allowed_extensions": sorted(app.config["ALLOWED_EXTENSIONS"])
        }

    # ---- 6. Paginas de error ----

    def error_response(code, title, message):
        if request.path.startswith("/api/"):
            return jsonify({"error": message}), code
        return render_template("errors/error.html", code=code, title=title, message=message), code

    @app.errorhandler(403)
    def forbidden(error):
        return error_response(403, "Acceso denegado", "No tienes permiso para ver esta página.")

    @app.errorhandler(404)
    def not_found(error):
        return error_response(404, "Página no encontrada", "El recurso que buscas no existe o fue movido.")

    @app.errorhandler(413)
    def too_large(error):
        return error_response(
            413, "Archivo demasiado grande",
            f"El archivo supera el límite de {app.config['MAX_UPLOAD_MB']} MB."
        )

    @app.errorhandler(503)
    def unavailable(error):
        return error_response(
            503, "Servidor ocupado",
            "Hay muchas operaciones en curso. Inténtalo de nuevo en unos segundos."
        )

    @app.errorhandler(CSRFError)
    def csrf_error(error):
        return error_response(
            400, "Formulario expirado",
            "La sesión del formulario expiró o no es válida. Recarga la página e inténtalo de nuevo."
        )

    @app.errorhandler(500)
    def server_error(error):
        db.session.rollback()
        return error_response(500, "Error del servidor", "Algo salió mal. Inténtalo de nuevo en un momento.")

    # ---- 7. Base de datos (tablas, esquema y administrador inicial) ----

    from app import database
    database.init_app(app)

    return app