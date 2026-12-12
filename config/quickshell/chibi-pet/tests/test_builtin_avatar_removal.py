import tempfile
import unittest
from avatar_library import AvatarLibrary


class BuiltinRemoval(unittest.TestCase):
    def test_hide_and_restore(self):
        with tempfile.TemporaryDirectory() as root:
            library = AvatarLibrary(root)
            library.delete('kurumi')
            self.assertFalse(library.exists('kurumi'))
            self.assertNotIn('kurumi', [a['id'] for a in library.catalog()])
            library.restore_builtins()
            self.assertTrue(library.exists('kurumi'))
            self.assertIn('kurumi', [a['id'] for a in library.catalog()])

    def test_never_hide_last_avatar(self):
        with tempfile.TemporaryDirectory() as root:
            library = AvatarLibrary(root)
            for avatar in ['castoria', 'rin-tohsaka', 'hiyuki', 'kurumi', 'sparkle']:
                library.delete(avatar)
            with self.assertRaisesRegex(ValueError, 'at least one'):
                library.delete('castorice')
