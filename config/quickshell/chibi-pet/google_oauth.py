"""Pure-stdlib Google OAuth2 PKCE flow and token manager for Chibi-Pet."""
import base64
import hashlib
import http.server
import json
import os
import pathlib
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

STATE_DIR = pathlib.Path.home() / ".local" / "state" / "chibi-pet"
CLIENT_FILE = STATE_DIR / "google_oauth_client.json"
TOKEN_FILE = STATE_DIR / "google_oauth_token.json"

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
CREDENTIALS_CONSOLE_URL = "https://console.cloud.google.com/apis/credentials"

SCOPES = [
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/calendar",
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/documents",
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/presentations",
]


def load_client_config(client_file: pathlib.Path | None = None) -> dict:
    path = client_file or CLIENT_FILE
    if not path.is_file():
        raise FileNotFoundError(f"Missing Google OAuth client file: {path}")
    raw = json.loads(path.read_text(encoding="utf-8"))
    cfg = raw.get("installed") or raw.get("web") or raw
    client_id = str(cfg.get("client_id") or "").strip()
    if not client_id:
        raise ValueError("Invalid Google OAuth client JSON: missing client_id")
    return {
        "client_id": client_id,
        "client_secret": str(cfg.get("client_secret") or "").strip(),
    }


def _save_token(data: dict, token_file: pathlib.Path | None = None) -> dict:
    path = token_file or TOKEN_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return data


def load_token(token_file: pathlib.Path | None = None) -> dict | None:
    path = token_file or TOKEN_FILE
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def has_credentials(client_file: pathlib.Path | None = None, token_file: pathlib.Path | None = None) -> bool:
    tok = load_token(token_file)
    if not tok:
        return False
    if tok.get("refresh_token"):
        return True
    return bool(tok.get("access_token") and float(tok.get("expires_at") or 0) > time.time() + 30)


def _post_form(url: str, form: dict) -> dict:
    body = urllib.parse.urlencode(form).encode("utf-8")
    req = urllib.request.Request(
        url, data=body, headers={"Content-Type": "application/x-www-form-urlencoded"}, method="POST"
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_access_token(client_file: pathlib.Path | None = None, token_file: pathlib.Path | None = None) -> str:
    tok = load_token(token_file)
    if not tok:
        raise RuntimeError("Google account not connected")
    if tok.get("access_token") and float(tok.get("expires_at") or 0) > time.time() + 60:
        return str(tok["access_token"])
    refresh = tok.get("refresh_token")
    if not refresh:
        raise RuntimeError("Google token expired and has no refresh_token")
    client = load_client_config(client_file)
    form = {
        "client_id": client["client_id"],
        "refresh_token": refresh,
        "grant_type": "refresh_token",
    }
    if client["client_secret"]:
        form["client_secret"] = client["client_secret"]
    refreshed = _post_form(TOKEN_URL, form)
    tok["access_token"] = refreshed["access_token"]
    tok["expires_at"] = time.time() + int(refreshed.get("expires_in", 3600))
    _save_token(tok, token_file)
    return str(tok["access_token"])


def start_browser_login(
    client_file: pathlib.Path | None = None,
    token_file: pathlib.Path | None = None,
    timeout: int = 180,
) -> dict:
    """Open Google OAuth consent screen in browser and wait for local callback."""
    client = load_client_config(client_file)
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode("ascii")
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    state = secrets.token_urlsafe(16)
    result = {"code": None, "error": None}
    done = threading.Event()

    class CallbackHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if qs.get("state", [None])[0] != state:
                result["error"] = "OAuth state mismatch"
            elif "error" in qs:
                result["error"] = qs["error"][0]
            else:
                result["code"] = qs.get("code", [None])[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            msg = "Google account connected to Chibi! You can close this tab." if result["code"] else f"OAuth error: {result['error']}"
            self.wfile.write(f"<html><body style='font-family:sans-serif;padding:24px'><h3>{msg}</h3></body></html>".encode("utf-8"))
            done.set()

        def log_message(self, format, *args):
            return

    server = http.server.HTTPServer(("127.0.0.1", 0), CallbackHandler)
    port = server.server_address[1]
    redirect_uri = f"http://127.0.0.1:{port}/callback"
    params = urllib.parse.urlencode({
        "client_id": client["client_id"],
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "state": state,
    })
    url = f"{AUTH_URL}?{params}"

    t = threading.Thread(target=lambda: _serve_until(server, done), daemon=True)
    t.start()
    webbrowser.open(url)
    if not done.wait(timeout):
        server.server_close()
        raise TimeoutError("Timed out waiting for Google OAuth in browser")
    server.server_close()
    if result["error"] or not result["code"]:
        raise RuntimeError(result["error"] or "Missing OAuth authorization code")

    form = {
        "client_id": client["client_id"],
        "code": result["code"],
        "code_verifier": verifier,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
    }
    if client["client_secret"]:
        form["client_secret"] = client["client_secret"]
    tok = _post_form(TOKEN_URL, form)
    tok["expires_at"] = time.time() + int(tok.get("expires_in", 3600))
    return _save_token(tok, token_file)


def _serve_until(server: http.server.HTTPServer, done: threading.Event) -> None:
    server.timeout = 0.5
    while not done.is_set():
        server.handle_request()


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "login":
        start_browser_login()
        print("Google OAuth connected:", TOKEN_FILE)
