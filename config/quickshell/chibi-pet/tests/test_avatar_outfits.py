import tempfile
import unittest
from pathlib import Path

from avatar_drafts import STATES
from avatar_outfits import toggle_outfit
from chat_store import ChatStore


class AvatarOutfits(unittest.TestCase):
    def test_switch_both_ways_and_reject_incomplete_outfit(self):
        with tempfile.TemporaryDirectory() as root:
            avatar_id = 'custom-' + 'a' * 32
            avatar = Path(root) / 'avatars' / avatar_id
            classic = avatar / 'outfits' / 'classic'
            classic.mkdir(parents=True)
            metadata = ChatStore(avatar)
            metadata.write('avatar', {'id': avatar_id, 'outfits': ['classic']})
            with self.assertRaisesRegex(ValueError, 'incomplete'):
                toggle_outfit(root, avatar_id)
            for state in STATES:
                for suffix in ('.png', '-frames.png'):
                    (avatar / (state + suffix)).touch()
                    (classic / (state + suffix)).touch()
            self.assertEqual(toggle_outfit(root, avatar_id), 'classic')
            self.assertEqual(metadata.read('avatar', {})['active_outfit'], 'classic')
            self.assertEqual(toggle_outfit(root, avatar_id), '')
            self.assertEqual(metadata.read('avatar', {})['active_outfit'], '')
            with self.assertRaises(ValueError):
                toggle_outfit(root, '../outside')
