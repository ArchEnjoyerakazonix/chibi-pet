"""Switch between locally installed outfits for a custom avatar."""
import json
import re
import sys
from pathlib import Path

from avatar_drafts import STATES
from chat_store import ChatStore


def toggle_outfit(root, avatar_id):
    if not isinstance(avatar_id, str) or not re.fullmatch(r'custom-[0-9a-f]{32}', avatar_id):
        raise ValueError('Invalid avatar')
    folder = Path(root) / 'avatars' / avatar_id
    store = ChatStore(folder)
    data = store.read('avatar', None)
    if not isinstance(data, dict) or data.get('id') != avatar_id or 'classic' not in data.get('outfits', []):
        raise ValueError('No alternate outfit available')
    new_outfit = '' if data.get('active_outfit') == 'classic' else 'classic'
    target = folder / 'outfits' / 'classic' if new_outfit else folder
    if not all((target / (state + suffix)).is_file() for state in STATES for suffix in ('.png', '-frames.png')):
        raise ValueError('Outfit is incomplete')
    data['active_outfit'] = new_outfit
    if not store.write('avatar', data):
        raise OSError('Could not save outfit')
    return new_outfit


if __name__ == '__main__':
    try:
        print(json.dumps({'ok': True, 'outfit': toggle_outfit(ChatStore().root, sys.argv[1])}))
    except Exception as exc:
        print(json.dumps({'ok': False, 'error': str(exc)}))
