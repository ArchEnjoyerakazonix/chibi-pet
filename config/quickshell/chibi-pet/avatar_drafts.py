"""Local avatar creation drafts. Drafts do not appear in the avatar library."""
import json
import re
import shutil
import uuid
from pathlib import Path

from chat_store import ChatStore

STATES = ('idle', 'thinking', 'speaking', 'error', 'listening', 'permission',
          'attachment', 'success', 'pout', 'sleepy', 'lonely', 'petting', 'blush', 'hover')
DRAFT_ID = re.compile(r'draft-[0-9a-f]{32}\Z')
MAX_REFERENCE_BYTES = 16 * 1024 * 1024


class AvatarDrafts:
    def __init__(self, root):
        self.root = Path(root) / 'avatar-drafts'

    def directory(self, draft_id):
        if not isinstance(draft_id, str) or not DRAFT_ID.fullmatch(draft_id):
            raise ValueError('Invalid draft ID')
        return self.root / draft_id

    def create(self, name, description, references):
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
            raise ValueError('Enter a name')
        if not isinstance(description, str) or not 1 <= len(description.strip()) <= 8000:
            raise ValueError('Describe the avatar')
        if not isinstance(references, list) or len(references) > 8:
            raise ValueError('Choose up to eight reference images')
        from PIL import Image
        checked = []
        for ref in references:
            if not isinstance(ref, str):
                raise ValueError('Invalid reference')
            path = Path(ref).expanduser().resolve(strict=True)
            if not path.is_file() or path.stat().st_size > MAX_REFERENCE_BYTES:
                raise ValueError('Reference must be an image under 16 MB')
            with Image.open(path) as image:
                if image.format not in ('PNG', 'JPEG', 'WEBP'):
                    raise ValueError('Use PNG, JPEG or WebP references')
                image.verify()
                extension = {'PNG': '.png', 'JPEG': '.jpg', 'WEBP': '.webp'}[image.format]
            checked.append((path, extension))
        draft_id = 'draft-' + uuid.uuid4().hex
        directory = self.directory(draft_id)
        directory.mkdir(parents=True, mode=0o700)
        try:
            files = []
            for i, (path, extension) in enumerate(checked):
                filename = f'reference-{i + 1}{extension}'
                shutil.copyfile(path, directory / filename)
                files.append(filename)
            draft = {'id': draft_id, 'name': name.strip(), 'description': description.strip(),
                     'references': files, 'states': {s: None for s in STATES}, 'status': 'draft'}
            if not ChatStore(directory).write('draft', draft):
                raise OSError('Unable to save draft')
            return draft
        except BaseException:
            shutil.rmtree(directory, ignore_errors=True)
            raise

    def read(self, draft_id):
        data = ChatStore(self.directory(draft_id)).read('draft', None)
        if not isinstance(data, dict) or data.get('id') != draft_id:
            raise ValueError('Draft not found')
        for state in STATES:
            data.setdefault('states', {}).setdefault(state, None)
        data.setdefault('frames', {})
        return data

    def list(self):
        drafts = []
        if self.root.exists():
            for path in self.root.iterdir():
                if DRAFT_ID.fullmatch(path.name) and path.is_dir():
                    try:
                        drafts.append(self.read(path.name))
                    except ValueError:
                        continue
        return drafts

    def generate_state(self, draft_id, state, client=None):
        if state not in STATES:
            raise ValueError('Unknown avatar state')
        draft = self.read(draft_id)
        directory = self.directory(draft_id)
        if state != 'idle' and not draft['states'].get('idle'):
            raise ValueError('Generate the idle pose first')
        from PIL import Image
        if client is None:
            from google import genai
            from integrations import gemini_key
            key = gemini_key()
            if not key:
                raise ValueError('Gemini API key is required for image generation')
            client = genai.Client(api_key=key)
        refs = [directory / p for p in draft['references']]
        if state != 'idle':
            refs.insert(0, directory / draft['states']['idle'])
        prompt = ("Create a horizontal sprite sheet with exactly four equal-width animation frames, "
                  "each showing the SAME full-body chibi desktop companion on a pure white background. "
                  "Keep scale, position, feet baseline, outfit and silhouette consistent across frames. "
                  "Animate a subtle blink and a small appropriate movement, without changing identity. "
                  "Leave a margin around each character; no text, borders, extra characters or shadows. "
                  f"Character: {draft['description']}. Pose or emotion: {state}. "
                  "Preserve the character's outfit, colors and identity from the reference images. "
                  "The first reference is the exact base appearance when provided.")
        images = []
        try:
            for path in refs:
                with Image.open(path) as image:
                    rgba = image.convert('RGBA')
                    background = Image.new('RGBA', rgba.size, 'white')
                    background.alpha_composite(rgba)
                    images.append(background.convert('RGB'))
            result = client.models.generate_content(model='gemini-2.5-flash-image', contents=[prompt, *images],
                config={'response_modalities': ['IMAGE'], 'image_config': {'aspect_ratio': '16:9'}})
            import io
            parts = [p for candidate in result.candidates or [] for p in (candidate.content.parts or [])]
            data = next((p.inline_data.data for p in parts if p.inline_data and p.inline_data.data), None)
            if not data:
                raise ValueError('Image provider returned no image')
            with Image.open(io.BytesIO(data)) as image:
                image.load()
                if image.width * image.height > 16000000:
                    raise ValueError('Generated image is too large')
                image = image.convert('RGBA')
                if image.width / image.height < 1.5 or image.width % 4:
                    raise ValueError('Image generator did not return a four-frame horizontal strip. Try regenerating this state.')
                # Process each frame independently to preserve the same canvas size.
                from collections import deque
                frame_width = image.width // 4
                strip = Image.new('RGBA', (543 * 4, 724), (0,0,0,0))
                for index in range(4):
                    frame = image.crop((index * frame_width, 0, (index + 1) * frame_width, image.height))
                    pixels = frame.load(); w, h = frame.size
                    seen = bytearray(w*h); queue = deque()
                    def add(x, y):
                        i = y*w+x
                        if not seen[i] and (pixels[x,y][3] == 0 or min(pixels[x,y][:3]) >= 245):
                            seen[i] = 1; queue.append((x,y))
                    for x in range(w): add(x,0); add(x,h-1)
                    for y in range(h): add(0,y); add(w-1,y)
                    while queue:
                        x,y = queue.popleft(); pixels[x,y] = (255,255,255,0)
                        if x: add(x-1,y)
                        if x+1<w: add(x+1,y)
                        if y: add(x,y-1)
                        if y+1<h: add(x,y+1)
                    if not frame.getbbox(): raise ValueError('Generated frame is empty')
                    frame.thumbnail((543, 724), Image.Resampling.LANCZOS)
                    strip.alpha_composite(frame, (index * 543 + (543-frame.width)//2, (724-frame.height)//2))
                filename = state + '.png'
                strip.crop((0, 0, 543, 724)).save(directory / filename)
                strip.save(directory / (state + '-frames.png'))
            draft['states'][state] = filename
            draft.setdefault('frames', {})[state] = state + '-frames.png'
            if not ChatStore(directory).write('draft', draft):
                raise OSError('Unable to save draft')
            return draft
        finally:
            for image in images: image.close()

    def publish(self, draft_id):
        draft = self.read(draft_id)
        if not all(draft['states'].get(s) and draft['frames'].get(s) and (self.directory(draft_id) / (s + '.png')).is_file() and (self.directory(draft_id) / (s + '-frames.png')).is_file() for s in STATES):
            raise ValueError('Generate animation frames for all states before adding the avatar')
        avatar_id = 'custom-' + uuid.uuid4().hex
        target = self.root.parent / 'avatars' / avatar_id
        target.mkdir(parents=True, mode=0o700)
        try:
            for state in STATES:
                shutil.copyfile(self.directory(draft_id) / (state + '.png'), target / (state + '.png'))
                shutil.copyfile(self.directory(draft_id) / (state + '-frames.png'), target / (state + '-frames.png'))
            if not ChatStore(target).write('avatar', {'id': avatar_id, 'name': draft['name'], 'frame_states': list(STATES)}):
                raise OSError('Could not save avatar')
            return avatar_id
        except BaseException:
            shutil.rmtree(target, ignore_errors=True)
            raise

if __name__ == '__main__':
    import sys
    try:
        req = json.loads(sys.stdin.readline())
        store = AvatarDrafts(ChatStore().root)
        action = req.get('action')
        if action == 'create':
            value = store.create(req.get('name'), req.get('description'), req.get('references', []))
        elif action == 'generate':
            value = store.generate_state(req.get('id'), req.get('state'))
        elif action == 'list':
            value = store.list()
        elif action == 'publish':
            value = store.publish(req.get('id'))
        elif action == 'export_task':
            task = req.get('task')
            prompt = req.get('prompt')
            path = Path(store.root).parent / 'avatar_task.json'
            path.write_text(json.dumps({'task': task, 'prompt': prompt}, ensure_ascii=False, indent=2))
            value = str(path)
        else:
            raise ValueError('Unknown draft action')
        print(json.dumps({'ok': True, 'value': value}, ensure_ascii=False), flush=True)
    except Exception as exc:
        message = str(exc)
        if 'RESOURCE_EXHAUSTED' in message or '429' in message:
            message = 'Gemini Image quota exceeded. Check Google AI Studio limits and billing, then click Continue.'
        print(json.dumps({'ok': False, 'error': message[:500]}, ensure_ascii=False), flush=True)
