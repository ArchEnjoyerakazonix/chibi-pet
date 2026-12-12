"""Shared Gemini Live voice choices and persisted preference."""
import os
import pathlib
import tempfile
import json
from urllib.parse import urlsplit

# Голос. Лежит отдельным файлом рядом с ключом, а не в настройках оболочки:
# те чистятся приложением настроек от незнакомых ключей, и голос оттуда
# вымело бы при первом же запуске.
VOICE_FILE = pathlib.Path.home() / ".config/quasar-companion/voice"

# Имена, которые сервер принимает у этой модели. Список не из документации —
# он проверен подстановкой: каждое имя открывало сессию, а выдуманное
# отвергалось с «voice api_name is not available for model».
VOICES = (
    "Achernar", "Achird", "Algenib", "Algieba", "Alnilam", "Aoede", "Autonoe",
    "Callirrhoe", "Charon", "Despina", "Enceladus", "Erinome", "Fenrir",
    "Gacrux", "Iapetus", "Kore", "Laomedeia", "Leda", "Orus", "Puck",
    "Pulcherrima", "Rasalgethi", "Sadachbia", "Sadaltager", "Schedar",
    "Sulafat", "Umbriel", "Vindemiatrix", "Zephyr", "Zubenelgenubi",
)
OPENAI_VOICES = ("alloy", "ash", "ballad", "coral", "echo", "sage", "shimmer", "verse", "marin", "cedar")
DEFAULT_VOICE = "Kore"
BACKENDS = ("antigravity", "codex", "hermes", "claude", "direct")
BACKEND_DEFAULTS = {"codex": "marin", "hermes": "Aoede", "claude": "Leda"}
STATE_FILE = pathlib.Path(os.environ.get("XDG_STATE_HOME", pathlib.Path.home() / ".local/state")) / "chibi-pet" / "voice_by_backend.json"

def provider_for(backend):
    if backend not in BACKENDS:
        raise ValueError("Unknown backend")
    try:
        saved = json.loads(STATE_FILE.read_text())
        provider = saved.get("providers", {}).get(backend)
        if provider in ("gemini", "openai", "custom"):
            return provider
    except (OSError, ValueError, AttributeError):
        pass
    return "openai" if backend == "codex" else "gemini"

def save_provider(backend, provider):
    if backend not in BACKENDS or provider not in ("gemini", "openai", "custom"):
        raise ValueError("Unknown voice provider or backend")
    try:
        saved = json.loads(STATE_FILE.read_text())
        if not isinstance(saved, dict): saved = {}
    except (OSError, ValueError):
        saved = {}
    saved.setdefault("providers", {})[backend] = provider
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=STATE_FILE.parent, delete=False) as f:
        temporary = pathlib.Path(f.name)
        try:
            json.dump(saved, f, ensure_ascii=False)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(STATE_FILE)
    finally:
        temporary.unlink(missing_ok=True)


def read_voice(backend: str | None = None) -> str:
    """Выбранный голос: файл, потом переменная среды, потом свой."""
    if backend is not None:
        if backend not in BACKENDS:
            raise ValueError("Unknown backend")
        if provider_for(backend) == "custom":
            return custom_config().get("voice", "")
        try:
            saved = json.loads(STATE_FILE.read_text())
            provider = provider_for(backend)
            chosen = saved.get(backend + ":" + provider, saved.get(backend)) if isinstance(saved, dict) else None
            choices = OPENAI_VOICES if provider == "openai" else VOICES
            if chosen in choices:
                return chosen
        except (OSError, ValueError):
            pass
        if provider_for(backend) == "openai":
            return "marin"
        if backend in BACKEND_DEFAULTS and BACKEND_DEFAULTS[backend] in VOICES:
            return BACKEND_DEFAULTS[backend]
    try:
        name = VOICE_FILE.read_text().strip()
    except OSError:
        name = ""
    name = name or os.environ.get("COMPANION_VOICE", "")
    # Неизвестное имя сервер отвергает при соединении, и компаньон тогда не
    # поднимается вовсе — а человек видит только, что «не работает».
    return name if name in VOICES else DEFAULT_VOICE



def save_voice(name: str, backend: str | None = None) -> None:
    choices = OPENAI_VOICES if backend and provider_for(backend) == "openai" else VOICES
    if name not in choices:
        raise ValueError("Unknown voice for this backend")
    target = VOICE_FILE
    content = name + "\n"
    if backend is not None:
        if backend not in BACKENDS:
            raise ValueError("Unknown backend")
        try:
            previous = json.loads(STATE_FILE.read_text())
            if not isinstance(previous, dict):
                previous = {}
        except (OSError, ValueError):
            previous = {}
        previous[backend + ":" + provider_for(backend)] = name
        target = STATE_FILE
        content = json.dumps(previous, ensure_ascii=False)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8",
                                         dir=target.parent, delete=False) as file:
            temporary = pathlib.Path(file.name)
            file.write(content)
        temporary.replace(target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def api_key(name: str) -> str:
    if name not in ("OPENAI_API_KEY", "GEMINI_API_KEY"):
        raise ValueError("Unknown API key")
    path = pathlib.Path.home() / ".config/quasar-companion/env"
    try:
        for line in reversed(path.read_text().splitlines()):
            key, separator, value = line.partition("=")
            if separator and not line.lstrip().startswith("#") and key.strip() == name and value.strip():
                return value.strip()
    except OSError:
        pass
    return os.environ.get(name, "")


def key_configured() -> bool:
    return bool(api_key("OPENAI_API_KEY"))


CUSTOM_FILE = STATE_FILE.parent / "custom_voice.json"

def custom_config():
    try:
        data = json.loads(CUSTOM_FILE.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}

def save_custom(data):
    if not isinstance(data, dict):
        raise ValueError("Invalid connection settings")
    url = data.get("url", "").strip()
    u = urlsplit(url)
    if (u.scheme not in ("ws", "wss") or not u.hostname or u.username or u.password or u.query or u.fragment
            or any(c.isspace() for c in url) or (u.scheme == "ws" and u.hostname not in ("localhost", "127.0.0.1", "::1"))):
        raise ValueError("Use a wss:// URL, or ws:// for localhost, without credentials or query")
    _ = u.port
    model, voice = data.get("model", "").strip(), data.get("voice", "").strip()
    key = data.get("key", "")
    if not model or not voice or len(model) > 256 or len(voice) > 256:
        raise ValueError("Enter a model and voice ID")
    if not isinstance(key, str) or len(key) > 8192 or "\n" in key or "\r" in key:
        raise ValueError("Invalid API key")
    previous = custom_config()
    if not key and not data.get("forget_key") and previous.get("url") == url:
        key = previous.get("key", "")
    CUSTOM_FILE.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=CUSTOM_FILE.parent, delete=False) as f:
        temp = pathlib.Path(f.name)
        try:
            json.dump({"url": url, "model": model, "voice": voice, "key": key}, f)
        except BaseException:
            temp.unlink(missing_ok=True)
            raise
    try:
        temp.replace(CUSTOM_FILE)
    finally:
        temp.unlink(missing_ok=True)


def save_api_key(name: str, key: str) -> None:
    if name not in ("OPENAI_API_KEY", "GEMINI_API_KEY"):
        raise ValueError("Unknown API key")
    if not isinstance(key, str) or not key.strip() or "\n" in key or "\r" in key or len(key) > 512:
        raise ValueError("Enter a valid API key")
    path = pathlib.Path.home() / ".config/quasar-companion/env"
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        lines = path.read_text().splitlines()
    except FileNotFoundError:
        lines = []
    lines = [line for line in lines if line.partition("=")[0].strip() != name]
    lines.append(name + "=" + key.strip())
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         delete=False) as file:
            temporary = pathlib.Path(file.name)
            file.write("\n".join(lines) + "\n")
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def save_openai_key(key: str) -> None:
    save_api_key("OPENAI_API_KEY", key)


if __name__ == "__main__":
    import json
    import sys

    try:
        backend = (sys.argv[3] if len(sys.argv) > 3 and sys.argv[1] in ("set", "set-provider") else
                   sys.argv[2] if len(sys.argv) > 2 and sys.argv[1] == "set-custom" else
                   sys.argv[2] if len(sys.argv) > 2 and sys.argv[1] in ("set-key", "set-gemini-key") else
                   sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] not in ("set", "set-key", "set-provider") else None)
        if len(sys.argv) > 1 and sys.argv[1] == "set":
            save_voice(sys.argv[2], backend)
        elif len(sys.argv) > 1 and sys.argv[1] == "set-provider":
            save_provider(backend, sys.argv[2])
        elif len(sys.argv) > 1 and sys.argv[1] == "set-custom":
            save_custom(json.loads(sys.stdin.readline()))
        elif len(sys.argv) > 1 and sys.argv[1] == "set-key":
            backend = backend or "codex"
            save_openai_key(sys.stdin.readline().rstrip("\n"))
        elif len(sys.argv) > 1 and sys.argv[1] == "set-gemini-key":
            backend = backend or "direct"
            save_api_key("GEMINI_API_KEY", sys.stdin.readline().rstrip("\n"))
        provider = provider_for(backend) if backend else "gemini"
        custom = custom_config()
        print(json.dumps({"ok": True, "voice": read_voice(backend), "voices": [] if provider == "custom" else OPENAI_VOICES if provider == "openai" else VOICES, "backend": backend, "provider": provider, "key_configured": key_configured(), "gemini_key_configured": bool(api_key("GEMINI_API_KEY")), "custom": {k: custom.get(k, "") for k in ("url", "model", "voice")} | {"has_key": bool(custom.get("key"))}}))
    except (ValueError, OSError, IndexError) as error:
        print(json.dumps({"ok": False, "error": str(error)}))
