# ==========================================================
# COMUNIDAD DIGITAL
# ARCHIVO: app/models/audit_log.py
# MODELO DE AUDITORIA (tabla "audit_logs")
# ==========================================================

from app.extensions import db
from app.models.base import utcnow


class AuditLog(db.Model):

    __tablename__ = "audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    action = db.Column(db.String(100), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("usuarios.id"))
    timestamp = db.Column(db.DateTime, default=utcnow)
    ip_address = db.Column(db.String(64))
    detail = db.Column(db.Text)

    def __repr__(self):
        return f"<AuditLog {self.action} user={self.user_id}>"