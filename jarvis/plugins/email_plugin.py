"""Plugin de correo electrónico vía IMAP/SMTP (compatible con Gmail App Password, Outlook, etc.)."""

from __future__ import annotations

import email
import imaplib
import smtplib
from email.header import decode_header
from email.message import EmailMessage

from jarvis.config import Settings
from jarvis.plugins.base import BasePlugin, tool


def _decode_mime(raw: str | None) -> str:
    if not raw:
        return ""
    parts = decode_header(raw)
    decoded = []
    for chunk, charset in parts:
        if isinstance(chunk, bytes):
            decoded.append(chunk.decode(charset or "utf-8", errors="replace"))
        else:
            decoded.append(str(chunk))
    return "".join(decoded)


class EmailPlugin(BasePlugin):
    """Permite leer, buscar y enviar correos electrónicos mediante IMAP y SMTP."""

    name = "email"
    display_name = "Correo Electrónico"
    description = "Lectura, búsqueda y envío de correos vía IMAP/SMTP (Gmail, Outlook, etc.)."
    category = "comunicación"

    def __init__(self, settings: Settings) -> None:
        super().__init__(enabled=settings.email_enabled)
        self.imap_host = settings.email_imap_host
        self.imap_port = settings.email_imap_port
        self.smtp_host = settings.email_smtp_host
        self.smtp_port = settings.email_smtp_port
        self.address = settings.email_address.strip()
        self.password = settings.email_password.strip()

    def is_configured(self) -> bool:
        return bool(self.address and self.password)

    def status_message(self) -> str:
        if self.is_configured():
            return f"Conectado ({self.address})"
        return "Configura EMAIL_ADDRESS y EMAIL_PASSWORD en .env"

    def _fetch_emails(self, criteria: str, limit: int) -> str:
        if not self.is_configured():
            return (
                "El servicio de correo no está configurado. Añade EMAIL_ADDRESS y "
                "EMAIL_PASSWORD (en Gmail usa una Contraseña de Aplicación) en .env."
            )

        with imaplib.IMAP4_SSL(self.imap_host, self.imap_port) as mail:
            mail.login(self.address, self.password)
            mail.select("INBOX")
            status, data = mail.search(None, criteria)
            if status != "OK" or not data or not data[0]:
                return "No se encontraron correos con ese criterio."

            ids = data[0].split()[-max(1, min(limit, 10)) :]
            summaries = []
            for msg_id in reversed(ids):
                st, msg_data = mail.fetch(msg_id, "(RFC822.HEADER)")
                if st != "OK" or not msg_data or not msg_data[0]:
                    continue
                raw_header = msg_data[0][1]
                if not isinstance(raw_header, bytes):
                    continue
                msg = email.message_from_bytes(raw_header)
                subject = _decode_mime(msg.get("Subject")) or "(Sin asunto)"
                sender = _decode_mime(msg.get("From")) or "Desconocido"
                date_str = msg.get("Date", "")
                summaries.append(f"- De: {sender} | Asunto: {subject} | Fecha: {date_str}")
            return "\n".join(summaries) if summaries else "La bandeja está vacía."

    @tool(
        name="leer_correos_recientes",
        description="Lista los correos electrónicos más recientes de la bandeja de entrada (o solo no leídos).",
    )
    def leer_correos_recientes(self, solo_no_leidos: bool = True, limite: int = 5) -> str:
        criteria = "UNSEEN" if solo_no_leidos else "ALL"
        return self._fetch_emails(criteria, limite)

    @tool(
        name="buscar_correos",
        description="Busca correos en la bandeja de entrada por palabra clave en el asunto o remitente.",
    )
    def buscar_correos(self, consulta: str, limite: int = 5) -> str:
        safe_q = consulta.replace('"', "").strip()
        criteria = f'(OR SUBJECT "{safe_q}" FROM "{safe_q}")'
        return self._fetch_emails(criteria, limite)

    @tool(
        name="enviar_correo",
        description="Envía un correo electrónico a un destinatario con asunto y cuerpo de mensaje.",
    )
    def enviar_correo(self, destinatario: str, asunto: str, cuerpo: str) -> str:
        if not self.is_configured():
            return (
                "No puedo enviar correos porque EMAIL_ADDRESS y EMAIL_PASSWORD "
                "no están configurados en .env."
            )

        msg = EmailMessage()
        msg["From"] = self.address
        msg["To"] = destinatario.strip()
        msg["Subject"] = asunto.strip()
        msg.set_content(cuerpo.strip())

        with smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=15) as server:
            server.starttls()
            server.login(self.address, self.password)
            server.send_message(msg)
        return f"Correo enviado correctamente a {destinatario}."
