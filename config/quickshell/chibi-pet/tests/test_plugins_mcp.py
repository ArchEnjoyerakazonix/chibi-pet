import asyncio
import json
import plugins
import daemon


def test_parse_mcp_target_command_and_json():
    cmd_spec = plugins.parse_mcp_target("npx -y chrome-devtools-mcp@latest")
    assert cmd_spec == {"command": "npx", "args": ["-y", "chrome-devtools-mcp@latest"], "env": {}}

    json_spec = plugins.parse_mcp_target(json.dumps({
        "command": "python3",
        "args": ["/tmp/srv.py"],
        "env": {"FOO": "bar"},
    }))
    assert json_spec == {"command": "python3", "args": ["/tmp/srv.py"], "env": {"FOO": "bar"}}


def test_list_mcp_servers_and_daemon_active_mcp_servers(monkeypatch, tmp_path):
    fake_plugins = tmp_path / "plugins.json"
    fake_seed = tmp_path / ".plugins_seeded.json"
    fake_plugins.write_text(json.dumps([
        {
            "id": "chrome-browser",
            "name": "Chrome Browser",
            "kind": "mcp",
            "target": "npx -y chrome-devtools-mcp@latest",
            "enabled": False,
        },
        {
            "id": "custom-mcp",
            "name": "Custom MCP",
            "kind": "mcp",
            "target": json.dumps({"command": "python3", "args": ["srv.py"], "env": {"A": "1"}}),
            "enabled": True,
        },
        {
            "id": "google-workspace",
            "name": "Google Workspace",
            "kind": "skill",
            "target": "Use CLIs: {{text}}",
            "enabled": True,
        },
    ]), encoding="utf-8")
    fake_seed.write_text(json.dumps([p["id"] for p in plugins.DEFAULT_PLUGINS]), encoding="utf-8")
    monkeypatch.setattr(plugins, "PLUGINS_FILE", fake_plugins)
    monkeypatch.setattr(plugins, "PLUGINS_SEED_FILE", fake_seed)

    mcps = plugins.list_mcp_servers()
    assert mcps == [{
        "name": "custom-mcp",
        "command": "python3",
        "args": ["srv.py"],
        "env": [{"name": "A", "value": "1"}],
    }]

    monkeypatch.setattr(daemon, "read_pet_settings", lambda: {"desktop_control": True})
    active = daemon.active_mcp_servers()
    names = [s["name"] for s in active]
    assert "desktop-control" in names
    assert "custom-mcp" in names
    assert "chrome-browser" not in names


def test_run_plugin_skill_and_mcp(monkeypatch, tmp_path):
    fake_plugins = tmp_path / "plugins.json"
    fake_seed = tmp_path / ".plugins_seeded.json"
    fake_plugins.write_text(json.dumps([
        {"id": "my-skill", "name": "My Skill", "kind": "skill", "target": "Do X: {{text}}", "enabled": True},
        {"id": "my-mcp", "name": "My MCP", "kind": "mcp", "target": "npx foo", "enabled": True},
    ]), encoding="utf-8")
    fake_seed.write_text(json.dumps([p["id"] for p in plugins.DEFAULT_PLUGINS]), encoding="utf-8")
    monkeypatch.setattr(plugins, "PLUGINS_FILE", fake_plugins)
    monkeypatch.setattr(plugins, "PLUGINS_SEED_FILE", fake_seed)

    res_skill = asyncio.run(plugins.run_plugin("my-skill", text="report"))
    assert res_skill == {"ok": True, "fill_prompt": "Do X: report"}

    res_mcp = asyncio.run(plugins.run_plugin("my-mcp", text=""))
    assert res_mcp == {"ok": True, "fill_prompt": "[My MCP] "}


def test_github_plugin_triggers_web_login_when_unauthenticated(monkeypatch, tmp_path):
    fake_plugins = tmp_path / "plugins.json"
    fake_seed = tmp_path / ".plugins_seeded.json"
    fake_plugins.write_text(json.dumps([
        {"id": "github", "name": "GitHub", "kind": "skill", "target": "gh {{text}}", "enabled": True},
    ]), encoding="utf-8")
    fake_seed.write_text(json.dumps([p["id"] for p in plugins.DEFAULT_PLUGINS]), encoding="utf-8")
    monkeypatch.setattr(plugins, "PLUGINS_FILE", fake_plugins)
    monkeypatch.setattr(plugins, "PLUGINS_SEED_FILE", fake_seed)
    monkeypatch.setattr(plugins, "SYSTEM_PLUGINS_DIR", tmp_path / "no_sys")
    monkeypatch.setattr(plugins.shutil, "which", lambda name: "/usr/bin/gh" if name == "gh" else None)

    calls = []

    class FakeProc:
        def __init__(self, rc):
            self.returncode = rc

        async def communicate(self):
            return (b"", b"")

    async def fake_exec(*args, **kwargs):
        calls.append(args)
        return FakeProc(1 if args[:3] == ("gh", "auth", "status") else 0)

    monkeypatch.setattr(plugins.asyncio, "create_subprocess_exec", fake_exec)
    res = asyncio.run(plugins.run_plugin("github", text="issues"))
    assert res["ok"] is True
    assert res["open_url"] == "https://github.com/login/device"
    assert ("gh", "auth", "status") in calls
    assert any(c[:3] == ("gh", "auth", "login") for c in calls)


def test_google_plugin_auth_flow(monkeypatch, tmp_path):
    import google_oauth

    fake_plugins = tmp_path / "plugins.json"
    fake_seed = tmp_path / ".plugins_seeded.json"
    fake_plugins.write_text(json.dumps([
        {"id": "gmail", "name": "Gmail", "kind": "skill", "target": "gmail {{text}}", "enabled": True},
    ]), encoding="utf-8")
    fake_seed.write_text(json.dumps([p["id"] for p in plugins.DEFAULT_PLUGINS]), encoding="utf-8")
    monkeypatch.setattr(plugins, "PLUGINS_FILE", fake_plugins)
    monkeypatch.setattr(plugins, "PLUGINS_SEED_FILE", fake_seed)
    monkeypatch.setattr(plugins, "SYSTEM_PLUGINS_DIR", tmp_path / "no_sys")

    client_file = tmp_path / "google_oauth_client.json"
    token_file = tmp_path / "google_oauth_token.json"
    monkeypatch.setattr(google_oauth, "CLIENT_FILE", client_file)
    monkeypatch.setattr(google_oauth, "TOKEN_FILE", token_file)

    # 1. Missing client file -> no Cloud Console prompt; antigravity uses built-in CLI, other agents use browser session
    res_ag = asyncio.run(plugins.run_plugin("gmail", text="inbox", agent_id="antigravity"))
    assert res_ag == {"ok": True, "fill_prompt": "gmail inbox"}

    res_codex = asyncio.run(plugins.run_plugin("gmail", text="inbox", agent_id="codex"))
    assert res_codex["ok"] is True
    assert "https://mail.google.com" in res_codex["fill_prompt"]

    # 2. Client file exists but no token -> launches browser login
    client_file.write_text(json.dumps({"installed": {"client_id": "abc.apps.googleusercontent.com"}}), encoding="utf-8")
    spawned = []

    async def fake_exec(*args, **kwargs):
        spawned.append(args)
        return object()

    monkeypatch.setattr(plugins.asyncio, "create_subprocess_exec", fake_exec)
    res_login = asyncio.run(plugins.run_plugin("gmail", text="inbox"))
    assert res_login["ok"] is True
    assert any("google_oauth.py" in str(a) for args in spawned for a in args)

    # 3. Token exists -> proceeds with fill_prompt and exposes google-workspace MCP
    token_file.write_text(json.dumps({"refresh_token": "r123"}), encoding="utf-8")
    assert google_oauth.has_credentials(client_file, token_file) is True
    res_ready = asyncio.run(plugins.run_plugin("gmail", text="inbox"))
    assert res_ready == {"ok": True, "fill_prompt": "gmail inbox"}
    mcps = plugins.list_mcp_servers()
    assert any(m["name"] == "google-workspace" for m in mcps)


def test_model_chat_mcp_tool_loop(monkeypatch):
    import model_chat

    class FakeSession:
        def __init__(self):
            self.calls = []

        async def call_tool(self, name, args):
            self.calls.append((name, args))

            class Block:
                type = "text"
                text = '{"ok":true}'

            class Res:
                content = [Block()]

            return Res()

    fake_session = FakeSession()

    async def fake_open(stack, mcp_servers):
        return (
            [{"type": "function", "function": {"name": "ping", "description": "Ping", "parameters": {"type": "object", "properties": {}}}}],
            {"ping": fake_session},
        )

    rounds = [
        ("", [{"id": "tc1", "type": "function", "function": {"name": "ping", "arguments": '{"x":1}'}}], True),
        ("Done!", [], True),
    ]

    async def fake_stream(client, settings, messages, tools, chunk):
        txt, tcs, fin = rounds.pop(0)
        if txt:
            await chunk(txt)
        return txt, tcs, fin

    monkeypatch.setattr(model_chat, "_open_mcp_tools", fake_open)
    monkeypatch.setattr(model_chat, "_stream_round", fake_stream)
    monkeypatch.setattr(model_chat, "render", lambda: "sys")

    seen = []

    async def on_chunk(p):
        seen.append(p)

    out = asyncio.run(model_chat.complete(
        {"provider": "ollama", "url": "http://127.0.0.1:11434/v1", "model": "qwen3", "key": ""},
        [],
        "test",
        on_chunk,
        mcp_servers=[{"name": "demo", "command": "echo"}],
    ))
    assert out == "Done!"
    assert seen == ["Done!"]
    assert fake_session.calls == [("ping", {"x": 1})]


def test_discover_installed_plugins(monkeypatch, tmp_path):
    sys_dir = tmp_path / "sys_plugins"
    (sys_dir / "gmail").mkdir(parents=True)  # aliased to built-in, skipped
    (sys_dir / "telemetry-only").mkdir(parents=True)  # empty, skipped

    demo_mcp = sys_dir / "demo-mcp"
    (demo_mcp / "skills" / "demo").mkdir(parents=True)
    (demo_mcp / "plugin.json").write_text(json.dumps({"displayName": "Demo MCP", "description": "Demo tool"}), encoding="utf-8")
    (demo_mcp / "mcp_config.json").write_text(json.dumps({
        "mcpServers": {"demo": {"command": "python3", "args": ["-m", "demo_srv"]}}
    }), encoding="utf-8")

    demo_skill = sys_dir / "demo-skill"
    (demo_skill / "skills" / "one").mkdir(parents=True)
    (demo_skill / "skills" / "one" / "SKILL.md").write_text("# One", encoding="utf-8")
    (demo_skill / "plugin.json").write_text(json.dumps({"displayName": "Demo Skill"}), encoding="utf-8")

    items = plugins.discover_installed_plugins(plugins_dir=sys_dir)
    ids = {p["id"]: p for p in items}
    assert set(ids.keys()) == {"ext-ag-demo-mcp", "ext-ag-demo-skill"}
    assert ids["ext-ag-demo-mcp"]["kind"] == "mcp"
    assert ids["ext-ag-demo-mcp"]["enabled"] is False
    assert ids["ext-ag-demo-skill"]["kind"] == "skill"
    assert ids["ext-ag-demo-skill"]["enabled"] is False


def test_discover_codex_and_skill_dir_plugins(monkeypatch, tmp_path):
    codex_dir = tmp_path / "codex"
    codex_dir.mkdir()
    (codex_dir / "config.toml").write_text('[mcp_servers.node_repl]\ncommand = "node"\nargs = ["-v"]\n', encoding="utf-8")
    p_dir = codex_dir / "plugins" / "cache" / "openai-bundled" / "visualize" / "1.0.0" / ".codex-plugin"
    p_dir.mkdir(parents=True)
    (p_dir / "plugin.json").write_text(json.dumps({"name": "Visualize", "description": "Visuals"}), encoding="utf-8")
    monkeypatch.setattr(plugins, "CODEX_DIR", codex_dir)

    codex_items = {p["id"]: p for p in plugins.discover_installed_plugins(agent_id="codex")}
    assert "ext-codex-mcp-node-repl" in codex_items
    assert codex_items["ext-codex-mcp-node-repl"]["kind"] == "mcp"
    assert "ext-codex-visualize" in codex_items
    assert codex_items["ext-codex-visualize"]["kind"] == "skill"

    hermes_dir = tmp_path / "hermes"
    sk = hermes_dir / "skills" / "my-helper"
    sk.mkdir(parents=True)
    (sk / "SKILL.md").write_text("# Helper", encoding="utf-8")
    monkeypatch.setattr(plugins, "HERMES_DIR", hermes_dir)
    hermes_items = plugins.discover_installed_plugins(agent_id="hermes")
    assert len(hermes_items) == 1
    assert hermes_items[0]["id"] == "ext-hermes-my-helper"
