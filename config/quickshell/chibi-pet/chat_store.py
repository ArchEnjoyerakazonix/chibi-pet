"""Private local history, independent of a provider's session lifetime."""
import json
import logging
import os
from pathlib import Path
import tempfile

STATE = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "chibi-pet"


class ChatStore:
    def __init__(self, root=STATE):
        self.root = Path(root)

    def path(self, name):
        return self.root / f"{name}.json"

    def read(self, name, default):
        try:
            return json.loads(self.path(name).read_text())
        except (OSError, ValueError):
            return default

    def write(self, name, value):
        temp = None
        try:
            self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.root,
                                             delete=False) as file:
                temp = Path(file.name)
                json.dump(value, file, ensure_ascii=False)
            temp.replace(self.path(name))
            return True
        except OSError as exc:
            logging.warning("Unable to save Chibi history: %s", exc)
            return False
        finally:
            if temp is not None and temp.exists():
                try:
                    temp.unlink()
                except OSError:
                    pass

    def thread(self, agent, cwd):
        from hashlib import sha256
        return f"text-{agent}-" + sha256(os.fsencode(cwd)).hexdigest()[:24]

    def append(self, name, user, assistant):
        turns = self.read(name, [])
        turns.append({"user": user[:16000], "assistant": assistant[:16000]})
        self.write(name, turns[-50:])
        return turns[-50:]

    def context(self, name):
        turns = self.read(name, [])
        lines = [f"User: {turn['user']}\nAssistant: {turn['assistant']}"
                 for turn in turns[-12:]]
        return "\n\n".join(lines)[-14000:]

    def archive(self, name):
        import uuid
        turns = self.read(name, [])
        if turns and not self.write(f"{name}-archive-{uuid.uuid4().hex}", turns):
            raise OSError("Unable to archive this chat")

    def archives(self, name):
        paths = sorted(self.root.glob(f"{name}-archive-*.json"),
                       key=lambda path: path.stat().st_mtime, reverse=True)
        result = []
        for path in paths[:30]:
            turns = self.read(path.stem, [])
            if turns:
                result.append({"id": path.stem, "title": turns[0]["user"][:100]})
        return result

    def restore(self, name, archive_id):
        if archive_id not in {item["id"] for item in self.archives(name)}:
            raise ValueError("Saved chat not found")
        turns = self.read(archive_id, [])
        if not turns:
            raise ValueError("Saved chat is empty")
        self.archive(name)
        if not self.write(name, turns):
            raise OSError("Unable to restore this chat")
        return turns
