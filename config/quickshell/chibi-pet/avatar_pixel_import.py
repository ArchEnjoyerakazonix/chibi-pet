"""Make a 24x24 editable copy of the current avatar's idle portrait."""
import json
import re
import sys
from pathlib import Path

from PIL import Image
from avatar_library import AvatarLibrary
from chat_store import ChatStore

BUILTINS = {
    'castorice': 'castorice-states-v1.png', 'castoria': 'castoria-states-v1.png',
    'rin-tohsaka': 'rin-states-v3.png', 'hiyuki': 'hiyuki-states-v1.png',
    'kurumi': 'kurumi-states-v1.png', 'sparkle': 'sparkle-states-v1.png',
}


def pixel_copy(state_root, assets, avatar_id):
    library = AvatarLibrary(state_root)
    entry = next((x for x in library.catalog() if x['id'] == avatar_id), None)
    if not entry:
        raise ValueError('Avatar not found')
    if entry['kind'] == 'pixel':
        return library.editable(avatar_id)
    if avatar_id in BUILTINS:
        path = Path(assets) / BUILTINS[avatar_id]
        clip = True
    elif re.fullmatch(r'custom-[0-9a-f]{32}', avatar_id):
        folder = Path(state_root) / 'avatars' / avatar_id
        metadata = ChatStore(folder).read('avatar', {})
        if metadata.get('active_outfit') == 'classic':
            folder = folder / 'outfits' / 'classic'
        path = folder / 'idle.png'
        clip = False
    else:
        raise ValueError('This avatar cannot be opened in the pixel editor')
    with Image.open(path) as source:
        image = source.convert('RGBA')
        if clip:
            image = image.crop((0, 0, 543, 724))
        image.thumbnail((24, 24), Image.Resampling.LANCZOS)
        canvas = Image.new('RGBA', (24, 24))
        canvas.alpha_composite(image, ((24-image.width)//2, 24-image.height))
        pixels = ['#{:02X}{:02X}{:02X}'.format(r, g, b) if a >= 96 else ''
                  for r, g, b, a in canvas.getdata()]
    if not any(pixels):
        raise ValueError('Avatar image is empty')
    return {'name': (entry['name'] + ' pixel')[:32], 'pixels': pixels}


if __name__ == '__main__':
    try:
        value = pixel_copy(ChatStore().root, Path(__file__).parent / 'assets', sys.argv[1])
        print(json.dumps({'ok': True, 'drawing': value}))
    except Exception as exc:
        print(json.dumps({'ok': False, 'error': str(exc)}))
