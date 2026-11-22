# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: app/models/resource.py
# MODELO DE RECURSOS DE LA BIBLIOTECA (tabla "recursos")
# ==========================================================

import re

from app.extensions import db
from app.models.base import escape_like, utcnow

STATUS_PENDING = "pendiente"
STATUS_APPROVED = "aprobado"
STATUS_REJECTED = "rechazado"

STATUS_LABELS = {
    STATUS_PENDING: "Pendiente",
    STATUS_APPROVED: "Aprobado",
    STATUS_REJECTED: "Rechazado"
}

TAG_PATTERN = re.compile(r"[a-z0-9áéíóúüñ_-]{2,24}")


class Resource(db.Model):

    __tablename__ = "recursos"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)

    # Ruta RELATIVA dentro de la carpeta de subidas (ej: pdfs/2026/11/ab12.pdf)
    # y nombre original que subio la persona.
    filename = db.Column(db.String(255), nullable=False)
    original_name = db.Column(db.String(255))
    file_size = db.Column(db.Integer, nullable=False, default=0)

    # Huella SHA-256 del archivo: permite comprobar que no se corrompio.
    sha256 = db.Column(db.String(64))

    category = db.Column(db.String(50), nullable=False)

    # Etiquetas guardadas como ",python,redes," (comas a ambos lados)
    tags = db.Column(db.String(200))

    uploaded_by = db.Column(db.Integer, db.ForeignKey("usuarios.id"))
    created_at = db.Column(db.DateTime, default=utcnow)
    updated_at = db.Column(db.DateTime)

    # Moderacion
    status = db.Column(db.String(20), nullable=False, default=STATUS_PENDING)
    reviewed_at = db.Column(db.DateTime)

    downloads = db.Column(db.Integer, nullable=False, default=0)

    uploader = db.relationship("User")

    SORT_OPTIONS = {
        "recientes": "Más recientes",
        "titulo": "Título (A-Z)",
        "descargas": "Más descargados"
    }

    # ---- Propiedades utiles para las plantillas ----

    @property
    def extension(self):
        name = self.original_name or self.filename or ""
        return name.rsplit(".", 1)[1].lower() if "." in name else ""

    @property
    def status_label(self):
        return STATUS_LABELS.get(self.status, self.status)

    @property
    def is_approved(self):
        return self.status == STATUS_APPROVED

    @property
    def tag_list(self):
        return [tag for tag in (self.tags or "").split(",") if tag]

    # ---- Etiquetas ----

    @staticmethod
    def parse_tags(raw, limit=5):
        """Convierte 'Python, Redes' en (['python', 'redes'], [errores])."""

        tags = []
        errors = []

        for part in (raw or "").split(","):

            tag = re.sub(r"\s+", "-", part.strip().lower())

            if not tag:
                continue

            if not TAG_PATTERN.fullmatch(tag):
                errors.append(
                    f"Etiqueta no válida: «{part.strip()[:24]}». "
                    "Usa de 2 a 24 letras, números, guion o guion bajo."
                )
                continue

            if tag not in tags:
                tags.append(tag)

        if len(tags) > limit:
            errors.append(f"Máximo {limit} etiquetas por recurso.")

        return tags, errors

    @staticmethod
    def pack_tags(tags):
        return ("," + ",".join(tags) + ",") if tags else None

    # ---- Consultas ----

    @classmethod
    def _search_filter(cls, query, q):
        if not q:
            return query

        pattern = f"%{escape_like(q)}%"

        return query.filter(
            db.or_(
                cls.title.ilike(pattern, escape="\\"),
                cls.description.ilike(pattern, escape="\\"),
                cls.original_name.ilike(pattern, escape="\\"),
                cls.tags.ilike(pattern, escape="\\")
            )
        )

    @classmethod
    def catalog(cls, q="", category="", sort="recientes", page=1, per_page=12, tag=""):
        """Catalogo publico: solo recursos aprobados."""

        query = cls.query.filter(cls.status == STATUS_APPROVED)
        query = cls._search_filter(query, q)

        if category:
            query = query.filter(cls.category == category)

        if tag:
            query = query.filter(cls.tags.ilike(f"%,{escape_like(tag)},%", escape="\\"))

        if sort == "titulo":
            query = query.order_by(cls.title.asc(), cls.id.desc())
        elif sort == "descargas":
            query = query.order_by(cls.downloads.desc(), cls.id.desc())
        else:
            query = query.order_by(cls.created_at.desc(), cls.id.desc())

        return query.paginate(page=page, per_page=per_page, error_out=False)

    @classmethod
    def admin_list(cls, status="pendiente", q="", page=1, per_page=15):
        """Listado del panel de administracion (cualquier estado)."""

        query = cls.query

        if status in STATUS_LABELS:
            query = query.filter(cls.status == status)

        query = cls._search_filter(query, q)
        query = query.order_by(cls.created_at.desc(), cls.id.desc())

        return query.paginate(page=page, per_page=per_page, error_out=False)

    @classmethod
    def tag_cloud(cls, limit=12):
        """Etiquetas mas usadas en recursos aprobados: [(etiqueta, cantidad)]."""

        counts = {}

        for resource in cls.query.filter(cls.status == STATUS_APPROVED).all():
            for tag in resource.tag_list:
                counts[tag] = counts.get(tag, 0) + 1

        ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))

        return ranked[:limit]

    def __repr__(self):
        return f"<Resource {self.id} {self.title!r} {self.status}>"