from pathlib import Path
import tempfile
import unittest

from PIL import Image
from avatar_drafts import AvatarDrafts, STATES
from avatar_library import AvatarLibrary


class DraftTests(unittest.TestCase):
    def test_generate_and_publish_all_states(self):
        import io
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            image = Image.new('RGB', (160, 60), 'white')
            for y in range(10, 55):
                for frame in range(4):
                    for x in range(10, 30): image.putpixel((frame * 40 + x, y), (100, 30, 90))
            data = io.BytesIO()
            image.save(data, format='PNG')
            part = SimpleNamespace(inline_data=SimpleNamespace(data=data.getvalue()))
            models = SimpleNamespace(generate_content=lambda **kwargs: SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part]))]))
            client = SimpleNamespace(models=models)
            drafts = AvatarDrafts(tmp)
            draft = drafts.create('Test', 'purple chibi', [])
            for state in STATES:
                draft = drafts.generate_state(draft['id'], state, client)
            avatar_id = drafts.publish(draft['id'])
            library = AvatarLibrary(tmp)
            self.assertTrue(library.exists(avatar_id))
            self.assertEqual(next(a for a in library.catalog() if a['id'] == avatar_id)['name'], 'Test')
            with Image.open(library.store.root / avatar_id / 'idle.png') as result:
                self.assertEqual(result.size, (543, 724))
                self.assertEqual(result.getpixel((0, 0))[3], 0)
            with Image.open(library.store.root / avatar_id / 'idle-frames.png') as result:
                self.assertEqual(result.size, (2172, 724))
                self.assertEqual(result.getpixel((0, 0))[3], 0)
            self.assertEqual(set(library.store.read(avatar_id + '/avatar', {})['frame_states']), set(STATES))
            library.delete(avatar_id)
            self.assertFalse(library.exists(avatar_id))
    def test_draft_copies_reference_and_stays_out_of_library(self):
        with tempfile.TemporaryDirectory() as tmp:
            image = Path(tmp) / 'reference.png'
            Image.new('RGBA', (8, 8), (1, 2, 3, 255)).save(image)
            drafts = AvatarDrafts(tmp)
            result = drafts.create('Example', 'A chibi with blue hair', [str(image)])
            image.unlink()
            self.assertTrue((drafts.directory(result['id']) / result['references'][0]).exists())
            self.assertEqual(set(result['states']), set(STATES))
            self.assertEqual(drafts.list()[0]['id'], result['id'])
            self.assertFalse((Path(tmp) / 'avatars').exists())

    def test_rejects_invalid_images_and_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            drafts = AvatarDrafts(tmp)
            path = Path(tmp) / 'not-image.png'
            path.write_text('not an image')
            with self.assertRaises((ValueError, OSError)):
                drafts.create('Example', 'description', [str(path)])
            with self.assertRaises(ValueError):
                drafts.read('../outside')
            self.assertEqual(drafts.list(), [])

    def test_legacy_draft_requires_animation_before_publish(self):
        from chat_store import ChatStore
        with tempfile.TemporaryDirectory() as tmp:
            drafts = AvatarDrafts(tmp)
            draft = drafts.create('Old', 'A chibi', [])
            del draft['states']['hover']
            self.assertTrue(ChatStore(drafts.directory(draft['id'])).write('draft', draft))
            restored = drafts.read(draft['id'])
            self.assertIsNone(restored['states']['hover'])
            self.assertEqual(restored['frames'], {})
            with self.assertRaisesRegex(ValueError, 'animation frames'):
                drafts.publish(draft['id'])

    def test_rejects_non_strip_generation_without_marking_state_complete(self):
        import io
        from types import SimpleNamespace
        image = io.BytesIO()
        Image.new('RGB', (60, 60), 'white').save(image, format='PNG')
        part = SimpleNamespace(inline_data=SimpleNamespace(data=image.getvalue()))
        models = SimpleNamespace(generate_content=lambda **kwargs: SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part]))]))
        with tempfile.TemporaryDirectory() as tmp:
            drafts = AvatarDrafts(tmp)
            draft = drafts.create('Test', 'A chibi', [])
            with self.assertRaisesRegex(ValueError, 'four-frame'):
                drafts.generate_state(draft['id'], 'idle', SimpleNamespace(models=models))
            self.assertIsNone(drafts.read(draft['id'])['states']['idle'])
