from pathlib import Path
import asyncio
import json
import sys
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import plugins


def test_add_toggle_delete_plugin(tmp_path, monkeypatch):
    monkeypatch.setattr(plugins, "PLUGINS_FILE", tmp_path / "plugins.json")
    monkeypatch.setattr(plugins, "PLUGINS_SEED_FILE", tmp_path / ".plugins_seeded.json")
    monkeypatch.setattr(plugins, "SYSTEM_PLUGINS_DIR", tmp_path / "no_sys_plugins")
    initial = plugins.load_plugins()
    assert len(initial) == len(plugins.DEFAULT_PLUGINS)
    assert any(p["id"] == "n8n-quick-note" for p in initial)

    items = plugins.add_plugin("Telegram Bot", "n8n_webhook", "/webhook/tg-send")
    added = next(p for p in items if p["name"] == "Telegram Bot")
    assert added["target"] == "http://127.0.0.1:5678/webhook/tg-send"
    assert added["enabled"] is True

    items = plugins.toggle_plugin(added["id"])
    toggled = next(p for p in items if p["id"] == added["id"])
    assert toggled["enabled"] is False

    items = plugins.delete_plugin(added["id"])
    assert all(p["id"] != added["id"] for p in items)


def test_disabled_plugins_cannot_run(tmp_path, monkeypatch):
    monkeypatch.setattr(plugins, "PLUGINS_FILE", tmp_path / "plugins.json")
    added = plugins.add_plugin("Prompt", "prompt", "hello {{text}}")[-1]
    assert asyncio.run(plugins.run_plugin(added["id"], text="world"))["fill_prompt"] == "hello world"
    plugins.toggle_plugin(added["id"])
    with pytest.raises(ValueError, match="disabled"):
        asyncio.run(plugins.run_plugin(added["id"], text="world"))


def test_n8n_healthcheck_requires_expected_response(monkeypatch):
    class Response:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def read(self, size): return json.dumps(self.data).encode()
    response = Response()
    monkeypatch.setattr(plugins.urllib.request, "urlopen", lambda *a, **kw: response)
    response.data = {"status": "ok"}
    assert plugins._n8n_healthcheck("http://127.0.0.1:5678")
    response.data = {"message": "another service"}
    assert not plugins._n8n_healthcheck("http://127.0.0.1:5678")


def test_chat_actions_find_and_read_workspace_files(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "notes 1.md").write_text("Meeting notes", encoding="utf-8")
    outside = tmp_path / "private.txt"
    outside.write_text("Private", encoding="utf-8")
    (workspace / "link.txt").symlink_to(outside)
    found = asyncio.run(plugins.run_plugin("files.find", "notes", cwd=str(workspace), from_chat=True))
    assert found["text"] == "notes 1.md"
    preview = asyncio.run(plugins.run_plugin("files.read", "notes 1.md", cwd=str(workspace), from_chat=True))
    assert preview["text"] == "Meeting notes"
    with pytest.raises(ValueError, match="inside the workspace"):
        asyncio.run(plugins.run_plugin("files.read", "link.txt", cwd=str(workspace), from_chat=True))


def test_chat_webhook_sends_only_explicit_arguments(tmp_path, monkeypatch):
    monkeypatch.setattr(plugins, "PLUGINS_FILE", tmp_path / "plugins.json")
    plugin = plugins.add_plugin("Telegram", "n8n_webhook", "telegram")[-1]
    monkeypatch.setattr(plugins, "_post_webhook", lambda url, payload: payload)
    payload = asyncio.run(plugins.run_plugin(plugin["id"], "hello", "previous reply",
                                            "/private/workspace", from_chat=True))
    assert payload == {"text": "hello", "plugin": plugin["id"], "source": "chibi-pet"}


def test_telegram_draft_fills_composer():
    response = asyncio.run(plugins.run_plugin("telegram.draft", "Привет!", from_chat=True))
    assert response["fill_prompt"].endswith("Привет!")


def test_browser_open_rejects_non_http_urls(tmp_path):
    result = asyncio.run(plugins.catalog_command("browser.open", "https://example.org", str(tmp_path)))
    assert result["open_url"] == "https://example.org"
    with pytest.raises(ValueError):
        asyncio.run(plugins.catalog_command("browser.open", "file:///etc/passwd", str(tmp_path)))


def test_managed_send_requires_one_confirmation(tmp_path, monkeypatch):
    monkeypatch.setattr(plugins, "STORE", plugins.ChatStore(tmp_path))
    sent = []
    def post(url, payload, *, managed):
        sent.append((url, payload, managed))
        return {"ok": True, "text": "sent"}
    monkeypatch.setattr(plugins, "_post_webhook", post)
    def run(action, text=""):
        return asyncio.run(plugins.catalog_command(action, text, str(tmp_path)))
    target = "http://127.0.0.1:5678/webhook/test"
    run("connect", "telegram.send " + target)
    pending = run("telegram.send", '{"chat":"test-room","text":"hello"}')
    assert "test-room" in pending["text"] and not sent
    token = pending["text"].split("/plugin confirm ")[1].split()[0]
    assert run("confirm", token)["text"] == "sent"
    assert sent == [(target, {"action": "telegram.send", "args": {"chat": "test-room", "text": "hello"},
                              "source": "chibi-pet"}, True)]
    with pytest.raises(ValueError, match="already used"):
        run("confirm", token)
    assert len(sent) == 1


def test_managed_healthcheck_and_catalog(tmp_path, monkeypatch):
    monkeypatch.setattr(plugins, "STORE", plugins.ChatStore(tmp_path))
    monkeypatch.setattr(plugins, "PLUGINS_FILE", tmp_path / "plugins.json")
    probes = []
    monkeypatch.setattr(plugins.catalog, "health_probe", lambda url: probes.append(url) or True)
    def run(action, text):
        return asyncio.run(plugins.catalog_command(action, text, str(tmp_path)))
    actions = plugins.list_actions()
    assert len({item["provider_name"] for item in actions if item["provider_name"] != "Custom"}) == 8
    item = next(item for item in actions if item["id"] == "mail.send")
    assert not item["configured"] and item["account"] and item["confirmation"]
    with pytest.raises(ValueError, match="separate"):
        run("connect", "mail.unread https://example.test/hook https://example.test/hook")
    run("connect", "mail.unread https://example.test/hook https://example.test/health")
    assert run("check", "mail.unread")["ok"]
    assert probes == ["https://example.test/health"]
