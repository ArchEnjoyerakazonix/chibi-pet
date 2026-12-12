"""Persistent library for the built-in Chibi poses and user-created pixel portraits."""

import re
import uuid
from pathlib import Path

from chat_store import ChatStore

GRID_SIZE = 24
DEFAULT_AVATAR = "castorice"
CLASSIC_AVATAR = "violet-classic"
CASTORICE_AVATAR = "castorice"
CASTORIA_AVATAR = "castoria"
RIN_AVATAR = "rin-tohsaka"
HIYUKI_AVATAR = "hiyuki"
KURUMI_AVATAR = "kurumi"
SPARKLE_AVATAR = "sparkle"
PIXEL_ID = re.compile(r"pixel-[0-9a-f]{32}")
CUSTOM_ID = re.compile(r"custom-[0-9a-f]{32}")
COLOR = re.compile(r"#[0-9a-fA-F]{6}")
BUILTINS = (CASTORICE_AVATAR, CASTORIA_AVATAR, RIN_AVATAR, HIYUKI_AVATAR, KURUMI_AVATAR, SPARKLE_AVATAR)


class AvatarLibrary:
    def __init__(self, state_directory):
        self.store = ChatStore(Path(state_directory) / "avatars")

    def hidden_builtins(self):
        data = self.store.read('hidden_builtins', [])
        return [x for x in data if x in BUILTINS] if isinstance(data, list) else []

    def restore_builtins(self):
        if not self.store.write('hidden_builtins', []):
            raise OSError('Could not restore avatars')

    def exists(self, avatar_id):
        if isinstance(avatar_id, str) and CUSTOM_ID.fullmatch(avatar_id):
            return (self.store.root / avatar_id / 'avatar.json').is_file() and (self.store.root / avatar_id / 'idle.png').is_file()
        if avatar_id in BUILTINS:
            return avatar_id not in self.hidden_builtins()
        if avatar_id == CLASSIC_AVATAR:
            return True
        return (
            isinstance(avatar_id, str) and PIXEL_ID.fullmatch(avatar_id) is not None
            and self.store.path(avatar_id).is_file() and self.image_path(avatar_id).is_file()
        )

    def image_path(self, avatar_id):
        return self.store.root / f"{avatar_id}.png"

    def catalog(self):
        avatars = [
            {"id": CASTORICE_AVATAR, "name": "Castorice", "kind": "animated"},
            {"id": CASTORIA_AVATAR, "name": "Castoria", "kind": "animated"},
            {"id": RIN_AVATAR, "name": "Rin", "kind": "animated"},
            {"id": HIYUKI_AVATAR, "name": "Hiyuki", "kind": "animated"},
            {"id": KURUMI_AVATAR, "name": "Kurumi", "kind": "animated"},
            {"id": SPARKLE_AVATAR, "name": "Sparkle", "kind": "animated"},
        ]
        hidden = self.hidden_builtins()
        avatars = [item for item in avatars if item['id'] not in hidden]
        for path in sorted(self.store.root.glob('custom-*'), reverse=True):
            if self.exists(path.name):
                item = ChatStore(path).read('avatar', {})
                if isinstance(item, dict) and isinstance(item.get('name'), str):
                    avatars.append({'id': path.name, 'name': item['name'], 'kind': 'custom'})
        for path in sorted(self.store.root.glob("pixel-*.json"), reverse=True):
            if not self.exists(path.stem):
                continue
            entry = self.store.read(path.stem, {})
            if isinstance(entry, dict) and isinstance(entry.get("name"), str):
                avatars.append({"id": path.stem, "name": entry["name"], "kind": "pixel"})
        return avatars

    def editable(self, avatar_id):
        if not isinstance(avatar_id, str) or not PIXEL_ID.fullmatch(avatar_id) or not self.exists(avatar_id):
            raise ValueError("Choose an avatar created in the pixel builder")
        data = self.store.read(avatar_id, {})
        if not isinstance(data, dict):
            raise ValueError("This drawing could not be read")
        self.validate(data.get("name"), data.get("pixels"))
        return data

    def delete(self, avatar_id):
        if avatar_id in BUILTINS:
            if avatar_id in self.hidden_builtins():
                raise ValueError('This avatar is no longer available')
            if len(self.catalog()) <= 1:
                raise ValueError('Keep at least one avatar')
            if not self.store.write('hidden_builtins', self.hidden_builtins() + [avatar_id]):
                raise OSError('Could not remove avatar')
            return
        if isinstance(avatar_id, str) and CUSTOM_ID.fullmatch(avatar_id) and self.exists(avatar_id):
            import shutil
            shutil.rmtree(self.store.root / avatar_id)
            return
        if not isinstance(avatar_id, str) or not PIXEL_ID.fullmatch(avatar_id):
            raise ValueError("Only avatars created in the pixel builder can be deleted")
        if not self.exists(avatar_id):
            raise ValueError("This avatar is no longer available")
        # Remove the metadata first so an interrupted deletion is not listed.
        self.store.path(avatar_id).unlink()
        self.image_path(avatar_id).unlink(missing_ok=True)

    @staticmethod
    def validate(name, pixels):
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 32 or not name.isprintable():
            raise ValueError("Enter a name from 1 to 32 characters")
        if not isinstance(pixels, list) or len(pixels) != GRID_SIZE ** 2:
            raise ValueError(f"The drawing must be {GRID_SIZE} × {GRID_SIZE} pixels")
        if any(pixel != "" and (not isinstance(pixel, str) or not COLOR.fullmatch(pixel))
               for pixel in pixels):
            raise ValueError("Use a valid color or a transparent cell")
        if not any(pixels):
            raise ValueError("Draw at least one pixel before saving")

    def save(self, name, pixels):
        from PIL import Image

        self.validate(name, pixels)
        avatar_id = f"pixel-{uuid.uuid4().hex}"
        image_path = self.image_path(avatar_id)
        self.store.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            image = Image.new("RGBA", (GRID_SIZE, GRID_SIZE))
            image.putdata([
                (*bytes.fromhex(pixel[1:]), 255) if pixel else (0, 0, 0, 0)
                for pixel in pixels
            ])
            with image_path.open("xb") as file:
                image.save(file, format="PNG")
            if not self.store.write(avatar_id, {"name": name.strip(), "pixels": pixels}):
                raise OSError("Could not save the drawing")
        except BaseException:
            image_path.unlink(missing_ok=True)
            raise
        return avatar_id
