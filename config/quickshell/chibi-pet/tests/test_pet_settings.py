from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import daemon
from chat_store import ChatStore


def test_chat_appearance_settings_validation_and_persistence(tmp_path, monkeypatch):
    store = ChatStore(tmp_path)
    monkeypatch.setattr(daemon, 'HISTORY', store)

    defaults = daemon.read_pet_settings()
    assert defaults['chat_opacity'] == 96
    assert defaults['chat_font_size'] == 12
    assert defaults['bubble_max_height'] == 245
    assert defaults['bubble_radius'] == 14

    updated = daemon.update_pet_settings({
        'chat_opacity': 80,
        'chat_font_size': 15,
        'bubble_max_height': 320,
        'bubble_radius': 18,
    })
    assert updated['chat_opacity'] == 80
    assert updated['chat_font_size'] == 15
    assert updated['bubble_max_height'] == 320
    assert updated['bubble_radius'] == 18

    reloaded = daemon.read_pet_settings()
    assert reloaded['chat_opacity'] == 80
    assert reloaded['chat_font_size'] == 15
    assert reloaded['bubble_max_height'] == 320
    assert reloaded['bubble_radius'] == 18


@pytest.mark.parametrize('bad_changes', [
    {'chat_opacity': 49},
    {'chat_opacity': 101},
    {'chat_font_size': 9},
    {'chat_font_size': 19},
    {'bubble_max_height': 140},
    {'bubble_max_height': 461},
    {'bubble_radius': 5},
    {'bubble_radius': 25},
])
def test_chat_appearance_settings_reject_out_of_bounds(tmp_path, monkeypatch, bad_changes):
    store = ChatStore(tmp_path)
    monkeypatch.setattr(daemon, 'HISTORY', store)

    with pytest.raises(ValueError):
        daemon.update_pet_settings(bad_changes)
