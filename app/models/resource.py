# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: app/models/resource.py
# MODELO DE RECURSOS DE LA BIBLIOTECA (tabla "recursos")
# ==========================================================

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


class Resource(db.Model):

    __tablename__ = "recursos"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)

    # Nombre con el que se guardo en el disco (aleatorio) y nombre original.
    filename = db.Column(db.String(255), nullable=False)
    original_name = db.Column(db.String(255))
    file_size = db.Column(db.Integer, nullable=False, default=0)

    category = db.Column(db.String(50), nullable=False)
    uploaded_by = db.Column(db.Integer, db.ForeignKey("usuarios.id"))
    created_at = db.Column(db.DateTime, default=utcnow)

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
                cls.original_name.ilike(pattern, escape="\\")
            )
        )

    @classmethod
    def catalog(cls, q="", category="", sort="recientes", page=1, per_page=12):
        """Catalogo publico: solo recursos aprobados."""

        query = cls.query.filter(cls.status == STATUS_APPROVED)
        query = cls._search_filter(query, q)

        if category:
            query = query.filter(cls.category == category)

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

    def __repr__(self):
        return f"<Resource {self.id} {self.title!r} {self.status}>"