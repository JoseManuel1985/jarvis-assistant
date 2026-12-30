# J.A.R.V.I.S. — Asistente Personal Modular

Asistente personal por voz y texto con **arquitectura desacoplada basada en eventos**, **sistema de plugins extensible** (Agenda, Calendario, Correo Electrónico, Búsqueda Web y Sistema) e **interfaz HUD futurista en tiempo real** vía FastAPI + WebSockets.

Diseñado especialmente para funcionar con fluidez en equipos con **CPU y GPU integrada**, combinando modelos gratuitos de baja latencia.

---

## Arquitectura

```mermaid
flowchart LR
    MIC["Micrófono / Wake-Word / Doble Palmada"] --> STT["STTProvider (Groq Whisper / faster-whisper)"]
    HUD["HUD Web (Canvas 3D + Chat)"] <--> WS["FastAPI + WebSockets"]
    STT --> ORCH["JarvisAssistant (Orquestador)"]
    WS <--> BUS["EventBus (Pub/Sub)"]
    ORCH <--> BUS
    ORCH <--> MEM["MemoryStore (SQLite)"]
    ORCH <--> LLM["LLMProvider (Gemini / Groq / Ollama)"]
    ORCH <--> REG["PluginRegistry"]
    REG --> P1["AgendaPlugin"]
    REG --> P2["CalendarPlugin"]
    REG --> P3["EmailPlugin"]
    REG --> P4["WebSearchPlugin"]
    REG --> P5["SystemPlugin"]
    ORCH --> TTS["TTSProvider (Edge TTS / Piper)"]
    TTS --> PLAY["AudioPlayer (RMS + Barge-in)"]
```

### Mejoras clave respecto a la v1 monolítica
* **Desacoplamiento total:** `EventBus` asíncrono, `AppState` protegido con locks y contratos abstractos para LLM, STT, TTS y plugins.
* **Cero polling en el HUD:** WebSockets en tiempo real reemplazan el `fetch` cada 80 ms, con soporte para escribir órdenes, gestionar tareas, activar/desactivar plugins e interrumpir a Jarvis al vuelo.
* **Persistencia real:** SQLite (`data/jarvis.db`) para agenda, historial de conversación y telemetría de acciones.
* **Menor latencia de voz:** división de respuestas por frases para empezar a hablar antes y opción de STT en nube gratis (`Groq whisper-large-v3-turbo`) con 0% carga en CPU.

---

## Modelos gratuitos recomendados (CPU + GPU integrada)

| Módulo | Recomendado gratis | Alternativa gratis | Configuración en `.env` |
| :--- | :--- | :--- | :--- |
| **Cerebro (LLM)** | **Google Gemini `gemini-3.5-flash-lite`** (Free Tier AI Studio) | **Groq `openai/gpt-oss-120b`** o **Ollama** local | `LLM_PROVIDER=gemini` |
| **Oído (STT)** | **Groq `whisper-large-v3-turbo`** (<0,5 s, 0% CPU) | **`faster-whisper` (`small`, `int8` CPU)** | `STT_PROVIDER=auto` |
| **Voz (TTS)** | **Microsoft `edge-tts`** (`es-ES-AlvaroNeural`, 0% CPU) | **Piper TTS** (100% offline en CPU) | `TTS_PROVIDER=edge` |

---

## Instalación rápida

```bash
git clone https://github.com/JoseManuel1985/jarvis-assistant.git
cd jarvis-assistant

python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

Edita `.env` y añade al menos tu clave gratuita de Google AI Studio (`GEMINI_API_KEY`). Si añades también una clave gratuita de Groq (`GROQ_API_KEY`), el reconocimiento de voz usará automáticamente `whisper-large-v3-turbo` sin cargar tu CPU.

Inicia J.A.R.V.I.S.:

```bash
python run.py
```

El HUD se abrirá en `http://127.0.0.1:8777`. Si no hay micrófono conectado, Jarvis arranca igualmente en modo HUD interactivo.

---

## Configuración de integraciones

### 1. Búsqueda Web (DuckDuckGo)
Funciona **gratis y sin API key** desde el primer minuto (`WEB_SEARCH_ENABLED=true`).

### 2. Correo Electrónico (IMAP / SMTP)
Compatible con Gmail, Outlook, Fastmail o cualquier servidor IMAP/SMTP:
1. En Gmail, activa la verificación en 2 pasos y crea una **Contraseña de aplicación**.
2. Rellena `EMAIL_ADDRESS` y `EMAIL_PASSWORD` en `.env`.

### 3. Calendario (Google Calendar o feed ICS)
* **Opción rápida (solo lectura):** pega la URL secreta en formato `.ics` de Google Calendar, iCloud u Outlook en `CALENDAR_ICS_URL`.
* **Opción completa (lectura y creación de eventos):** descarga `credentials.json` (OAuth 2.0 Desktop App) desde Google Cloud Console con la API de Google Calendar habilitada y colócalo en la raíz del proyecto.

---

## Cómo crear tu propio plugin

Añadir una nueva integración (domótica, Spotify, Notion, Home Assistant, etc.) solo requiere heredar de `BasePlugin` y decorar los métodos con `@tool`:

```python
from jarvis.plugins.base import BasePlugin, tool


class MiPlugin(BasePlugin):
    name = "mi_servicio"
    display_name = "Mi Servicio"
    description = "Integración personalizada."
    category = "custom"

    @tool(description="Saluda a una persona por su nombre.")
    def saludar(self, nombre: str) -> str:
        return f"Hola {nombre}, servicio conectado."
```

Regístralo en `JarvisAssistant._register_default_plugins()` y el esquema JSON se generará automáticamente para Gemini, Groq y Ollama.

---

## Tests

```bash
pytest
```

## Licencia

MIT
