"""Plugin de utilidades del sistema: hora, apertura de webs y telemetría de hardware."""

from __future__ import annotations

import platform
import webbrowser
from datetime import datetime

from jarvis.plugins.base import BasePlugin, tool

_KNOWN_SITES = {
    "google": "https://www.google.com",
    "youtube": "https://www.youtube.com",
    "gmail": "https://mail.google.com",
    "calendario": "https://calendar.google.com",
    "calendar": "https://calendar.google.com",
    "github": "https://github.com",
    "maps": "https://maps.google.com",
    "drive": "https://drive.google.com",
}


class SystemPlugin(BasePlugin):
    """Herramientas locales de sistema, navegador y telemetría."""

    name = "system"
    display_name = "Sistema"
    description = "Fecha/hora, apertura rápida de webs y telemetría CPU/RAM."
    category = "sistema"

    @tool(
        name="obtener_fecha_hora",
        description="Devuelve la fecha, día de la semana y hora actual del sistema.",
    )
    def obtener_fecha_hora(self) -> str:
        now = datetime.now()
        return now.strftime("Fecha actual: %A %d/%m/%Y, hora: %H:%M:%S")

    @tool(
        name="abrir_sitio_web",
        description="Abre una web conocida (google, youtube, gmail, calendario, github, maps, drive) o una URL https en el navegador.",
    )
    def abrir_sitio_web(self, sitio: str) -> str:
        key = sitio.strip().lower()
        url = _KNOWN_SITES.get(key)
        if not url and key.startswith(("https://", "http://")):
            url = sitio.strip()
        if not url:
            available = ", ".join(sorted(_KNOWN_SITES))
            return f"No conozco «{sitio}». Sitios rápidos disponibles: {available}."
        webbrowser.open(url)
        return f"Abriendo {url} en el navegador."

    @tool(
        name="estado_sistema",
        description="Devuelve el estado actual de CPU, memoria RAM y sistema operativo del equipo.",
    )
    def estado_sistema(self) -> str:
        base = f"Sistema: {platform.system()} {platform.release()}."
        try:
            import psutil

            cpu = psutil.cpu_percent(interval=0.2)
            ram = psutil.virtual_memory()
            return (
                f"{base} CPU al {cpu:.0f}%, RAM usada al {ram.percent:.0f}% "
                f"({ram.used / (1024**3):.1f} GB de {ram.total / (1024**3):.1f} GB)."
            )
        except Exception:
            return base
