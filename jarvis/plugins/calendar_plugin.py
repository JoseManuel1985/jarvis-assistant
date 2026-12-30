"""Plugin de calendario compatible con Google Calendar (OAuth2) y feeds ICS (iCloud/Outlook/Google)."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx

from jarvis.config import Settings
from jarvis.plugins.base import BasePlugin, tool

logger = logging.getLogger(__name__)

_GOOGLE_SCOPES = ["https://www.googleapis.com/auth/calendar"]


class CalendarPlugin(BasePlugin):
    """Consulta y crea eventos en Google Calendar o lee eventos desde un feed ICS."""

    name = "calendar"
    display_name = "Calendario"
    description = "Consulta y creación de eventos con Google Calendar OAuth2 o feed ICS."
    category = "productividad"

    def __init__(self, settings: Settings) -> None:
        super().__init__(enabled=settings.calendar_enabled)
        self.credentials_file = Path(settings.google_calendar_credentials_file)
        self.token_file = Path(settings.google_calendar_token_file)
        self.calendar_id = settings.google_calendar_id
        self.ics_url = settings.calendar_ics_url.strip()

    def _has_google_oauth(self) -> bool:
        return self.credentials_file.exists() or self.token_file.exists()

    def is_configured(self) -> bool:
        return bool(self._has_google_oauth() or self.ics_url)

    def status_message(self) -> str:
        if self._has_google_oauth():
            return "Google Calendar listo"
        if self.ics_url:
            return "Feed ICS configurado (solo lectura)"
        return "Añade credentials.json o CALENDAR_ICS_URL en .env"

    def _get_google_service(self) -> Any:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build

        creds = None
        if self.token_file.exists():
            creds = Credentials.from_authorized_user_file(
                str(self.token_file), _GOOGLE_SCOPES
            )
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(
                    str(self.credentials_file), _GOOGLE_SCOPES
                )
                creds = flow.run_local_server(port=0)
            self.token_file.parent.mkdir(parents=True, exist_ok=True)
            self.token_file.write_text(creds.to_json(), encoding="utf-8")
        return build("calendar", "v3", credentials=creds)

    def _list_ics_events(self, days: int) -> list[dict[str, str]]:
        from icalendar import Calendar

        resp = httpx.get(self.ics_url, timeout=12.0, follow_redirects=True)
        resp.raise_for_status()
        cal = Calendar.from_ical(resp.content)
        now = datetime.now(timezone.utc)
        end = now + timedelta(days=days)
        events: list[dict[str, str]] = []

        for component in cal.walk("VEVENT"):
            dtstart = component.get("dtstart")
            if not dtstart:
                continue
            dt = dtstart.dt
            if not isinstance(dt, datetime):
                dt = datetime(dt.year, dt.month, dt.day, tzinfo=timezone.utc)
            elif dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            if now - timedelta(hours=2) <= dt <= end:
                events.append(
                    {
                        "start": dt.astimezone().strftime("%d/%m %H:%M"),
                        "summary": str(component.get("summary", "Evento sin título")),
                    }
                )
        events.sort(key=lambda e: e["start"])
        return events

    def get_upcoming_events_data(self, days: int = 3) -> list[dict[str, str]]:
        """Devuelve eventos estructurados para mostrar en el panel del HUD."""
        if not self.is_configured():
            return []
        try:
            if self._has_google_oauth():
                service = self._get_google_service()
                now = datetime.now(timezone.utc)
                time_max = now + timedelta(days=days)
                res = (
                    service.events()
                    .list(
                        calendarId=self.calendar_id,
                        timeMin=now.isoformat(),
                        timeMax=time_max.isoformat(),
                        maxResults=10,
                        singleEvents=True,
                        orderBy="startTime",
                    )
                    .execute()
                )
                out: list[dict[str, str]] = []
                for ev in res.get("items", []):
                    start_raw = ev.get("start", {}).get("dateTime") or ev.get(
                        "start", {}
                    ).get("date", "")
                    out.append(
                        {
                            "start": start_raw[:16].replace("T", " "),
                            "summary": ev.get("summary", "Sin título"),
                        }
                    )
                return out
            if self.ics_url:
                return self._list_ics_events(days)
        except Exception as exc:
            logger.warning("No se pudieron cargar eventos del calendario: %s", exc)
        return []

    @tool(
        name="ver_eventos_calendario",
        description="Consulta los próximos eventos del calendario en los siguientes días (por defecto 7).",
    )
    def ver_eventos_calendario(self, dias: int = 7) -> str:
        if not self.is_configured():
            return (
                "El calendario aún no está configurado. Coloca tu credentials.json de "
                "Google Calendar o define CALENDAR_ICS_URL en el archivo .env."
            )
        events = self.get_upcoming_events_data(days=max(1, min(dias, 30)))
        if not events:
            return f"No hay eventos programados en los próximos {dias} días."
        return "\n".join(f"- {ev['start']}: {ev['summary']}" for ev in events)

    @tool(
        name="crear_evento_calendario",
        description=(
            "Crea un evento en Google Calendar. inicio_iso debe ir en formato ISO "
            "como '2026-12-31T10:00:00' y duracion_minutos es un entero (por defecto 60)."
        ),
    )
    def crear_evento_calendario(
        self,
        titulo: str,
        inicio_iso: str,
        duracion_minutos: int = 60,
        descripcion: str = "",
    ) -> str:
        if not self._has_google_oauth():
            return (
                "Para crear eventos necesito Google Calendar OAuth2 (credentials.json). "
                "Si prefieres, puedo apuntarlo en tu agenda local."
            )
        start_dt = datetime.fromisoformat(inicio_iso)
        if start_dt.tzinfo is None:
            start_dt = start_dt.astimezone()
        end_dt = start_dt + timedelta(minutes=max(10, duracion_minutos))

        service = self._get_google_service()
        body = {
            "summary": titulo,
            "description": descripcion,
            "start": {"dateTime": start_dt.isoformat()},
            "end": {"dateTime": end_dt.isoformat()},
        }
        created = service.events().insert(calendarId=self.calendar_id, body=body).execute()
        return f"Evento «{created.get('summary', titulo)}» creado para el {start_dt.strftime('%d/%m/%Y a las %H:%M')}."
