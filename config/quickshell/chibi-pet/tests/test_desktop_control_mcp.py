from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import daemon
from chat_store import ChatStore
import desktop_control_mcp as dc


def test_parse_key_combo():
    assert dc.parse_key_combo("enter") == ["28:1", "28:0"]
    assert dc.parse_key_combo("ctrl+c") == ["29:1", "46:1", "46:0", "29:0"]
    assert dc.parse_key_combo("ctrl+shift+t") == ["29:1", "42:1", "20:1", "20:0", "42:0", "29:0"]
    with pytest.raises(ValueError):
        dc.parse_key_combo("nonexistent_key_xyz")


def test_match_window():
    clients = [
        {"address": "0xabc", "class": "zen", "title": "Google Cloud Console"},
        {"address": "0xdef", "class": "kitty", "title": "shell"},
    ]
    assert dc.match_window(clients, "0xDEF")["class"] == "kitty"
    assert dc.match_window(clients, "cloud")["address"] == "0xabc"
    assert dc.match_window(clients, "missing") is None


def test_parse_tesseract_tsv_single_and_multiword():
    tsv = (
        "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
        "5\t1\t1\t1\t1\t1\t100\t200\t40\t20\t95\tSend\n"
        "5\t1\t1\t1\t2\t1\t300\t400\t50\t20\t91\tBilling\n"
        "5\t1\t1\t1\t2\t2\t360\t400\t70\t20\t89\tSupport\n"
    )
    single = dc.parse_tesseract_tsv(tsv, "send", ox=10, oy=20)
    assert len(single) == 1
    assert single[0]["cx"] == 130
    assert single[0]["cy"] == 230

    multi = dc.parse_tesseract_tsv(tsv, "billing support")
    assert len(multi) == 1
    assert multi[0]["box"] == [300, 400, 430, 420]
    assert multi[0]["cx"] == 365


def test_daemon_desktop_mcp_toggle_and_permissions(tmp_path, monkeypatch):
    store = ChatStore(tmp_path)
    monkeypatch.setattr(daemon, "HISTORY", store)

    assert len(daemon.desktop_control_mcp_servers()) == 1
    daemon.update_pet_settings({"desktop_control": False})
    assert daemon.desktop_control_mcp_servers() == []
    daemon.update_pet_settings({"desktop_control": True})
    assert len(daemon.desktop_control_mcp_servers()) == 1

    assert daemon.should_auto_approve("default", {"name": "screenshot", "kind": "other", "args": {}}, "/tmp") is True
    assert daemon.should_auto_approve("default", {"name": "find_text", "kind": "other", "args": {"query": "ok"}}, "/tmp") is True
    assert daemon.should_auto_approve("default", {"name": "list_windows", "kind": "other", "args": {}}, "/tmp") is True
    assert daemon.should_auto_approve("default", {"name": "click_text", "kind": "other", "args": {"query": "Send"}}, "/tmp") is False
    assert daemon.should_auto_approve("default", {"name": "paste_text", "kind": "other", "args": {"text": "hi"}}, "/tmp") is False
