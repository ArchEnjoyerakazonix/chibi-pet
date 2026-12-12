#!/usr/bin/env python3
"""Compact Google Workspace MCP server for Chibi-Pet (works across all ACP agents)."""
import base64
import datetime as dt
from email.message import EmailMessage
import json
import urllib.error
import urllib.parse
import urllib.request

from mcp.server.fastmcp import FastMCP
import google_oauth

mcp = FastMCP("google-workspace")


def _compact(data) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def _api(url: str, method: str = "GET", body: dict | None = None) -> dict:
    token = google_oauth.get_access_token()
    headers = {"Authorization": f"Bearer {token}"}
    raw = None
    if body is not None:
        raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=raw, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            txt = resp.read().decode("utf-8", errors="replace").strip()
            return json.loads(txt) if txt else {}
    except urllib.error.HTTPError as exc:
        err = exc.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"Google API HTTP {exc.code}: {err}") from exc


def _hdr(headers: list[dict], name: str) -> str:
    target = name.lower()
    for h in headers or []:
        if str(h.get("name", "")).lower() == target:
            return str(h.get("value", ""))
    return ""


def _extract_body(payload: dict) -> str:
    if not isinstance(payload, dict):
        return ""
    body_data = (payload.get("body") or {}).get("data")
    if body_data and str(payload.get("mimeType", "")).startswith("text/plain"):
        return base64.urlsafe_b64decode(body_data + "==").decode("utf-8", errors="replace")
    for part in payload.get("parts") or []:
        txt = _extract_body(part)
        if txt:
            return txt
    if body_data:
        return base64.urlsafe_b64decode(body_data + "==").decode("utf-8", errors="replace")
    return ""


@mcp.tool()
def gmail_search(query: str = "in:inbox", max_results: int = 10) -> str:
    """Search Gmail messages and return compact metadata."""
    n = max(1, min(25, int(max_results)))
    q = urllib.parse.urlencode({"q": query, "maxResults": n})
    listing = _api(f"https://gmail.googleapis.com/gmail/v1/users/me/messages?{q}")
    out = []
    for item in (listing.get("messages") or [])[:n]:
        mid = item["id"]
        msg = _api(f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{mid}?format=metadata&metadataHeaders=Subject&metadataHeaders=From&metadataHeaders=Date")
        hdrs = (msg.get("payload") or {}).get("headers") or []
        out.append({
            "id": mid,
            "s": _hdr(hdrs, "Subject")[:120],
            "f": _hdr(hdrs, "From")[:80],
            "d": _hdr(hdrs, "Date")[:32],
            "sn": str(msg.get("snippet") or "")[:120],
        })
    return _compact({"msgs": out})


@mcp.tool()
def gmail_read(message_id: str) -> str:
    """Read a Gmail message by ID."""
    msg = _api(f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{urllib.parse.quote(message_id)}?format=full")
    payload = msg.get("payload") or {}
    hdrs = payload.get("headers") or []
    return _compact({
        "id": msg.get("id"),
        "s": _hdr(hdrs, "Subject"),
        "f": _hdr(hdrs, "From"),
        "t": _hdr(hdrs, "To"),
        "d": _hdr(hdrs, "Date"),
        "body": _extract_body(payload)[:8000],
    })


@mcp.tool()
def gmail_send(to: str, subject: str, body: str) -> str:
    """Send an email via Gmail."""
    em = EmailMessage()
    em["To"] = to
    em["Subject"] = subject
    em.set_content(body)
    raw = base64.urlsafe_b64encode(em.as_bytes()).decode("ascii")
    res = _api("https://gmail.googleapis.com/gmail/v1/users/me/messages/send", method="POST", body={"raw": raw})
    return _compact({"ok": True, "id": res.get("id")})


@mcp.tool()
def calendar_list(days: int = 7, max_results: int = 15) -> str:
    """List upcoming Google Calendar events."""
    now = dt.datetime.now(dt.timezone.utc)
    end = now + dt.timedelta(days=max(1, min(60, int(days))))
    q = urllib.parse.urlencode({
        "timeMin": now.isoformat(),
        "timeMax": end.isoformat(),
        "singleEvents": "true",
        "orderBy": "startTime",
        "maxResults": max(1, min(50, int(max_results))),
    })
    res = _api(f"https://www.googleapis.com/calendar/v3/calendars/primary/events?{q}")
    events = [{
        "id": ev.get("id"),
        "s": ev.get("summary"),
        "st": (ev.get("start") or {}).get("dateTime") or (ev.get("start") or {}).get("date"),
        "en": (ev.get("end") or {}).get("dateTime") or (ev.get("end") or {}).get("date"),
    } for ev in res.get("items") or []]
    return _compact({"events": events})


@mcp.tool()
def calendar_create(summary: str, start_iso: str, end_iso: str, description: str = "") -> str:
    """Create a Google Calendar event (ISO-8601 timestamps with offset, e.g. 2026-11-30T10:00:00+04:00)."""
    payload = {
        "summary": summary,
        "start": {"dateTime": start_iso},
        "end": {"dateTime": end_iso},
    }
    if description:
        payload["description"] = description
    res = _api("https://www.googleapis.com/calendar/v3/calendars/primary/events", method="POST", body=payload)
    return _compact({"ok": True, "id": res.get("id"), "link": res.get("htmlLink")})


@mcp.tool()
def drive_search(query: str = "", max_results: int = 15) -> str:
    """Search files in Google Drive."""
    q_parts = ["trashed = false"]
    if query.strip():
        escaped = query.strip().replace("'", "\\'")
        q_parts.append(f"name contains '{escaped}'")
    params = urllib.parse.urlencode({
        "q": " and ".join(q_parts),
        "pageSize": max(1, min(50, int(max_results))),
        "fields": "files(id,name,mimeType,modifiedTime,webViewLink)",
        "orderBy": "modifiedTime desc",
    })
    res = _api(f"https://www.googleapis.com/drive/v3/files?{params}")
    files = [{
        "id": f.get("id"),
        "n": f.get("name"),
        "m": f.get("mimeType"),
        "t": f.get("modifiedTime"),
        "u": f.get("webViewLink"),
    } for f in res.get("files") or []]
    return _compact({"files": files})


@mcp.tool()
def docs_read(document_id: str) -> str:
    """Read plain text from a Google Doc by ID."""
    doc = _api(f"https://docs.googleapis.com/v1/documents/{urllib.parse.quote(document_id)}")
    parts = []
    for elem in (doc.get("body") or {}).get("content") or []:
        para = elem.get("paragraph")
        if not para:
            continue
        for run in para.get("elements") or []:
            tr = run.get("textRun")
            if tr and tr.get("content"):
                parts.append(tr["content"])
    return _compact({"title": doc.get("title"), "text": "".join(parts)[:12000]})


if __name__ == "__main__":
    mcp.run()
