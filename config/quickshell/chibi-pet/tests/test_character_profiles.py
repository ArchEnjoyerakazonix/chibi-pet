import tempfile
import unittest
from unittest.mock import patch

from chat_store import ChatStore
import prompt_profile


class CharacterProfiles(unittest.TestCase):
    def test_selected_character_and_user_preferences(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = ChatStore(tmp)
            with patch.object(prompt_profile, 'STORE', store):
                store.write('prompt_profile', {'communication': 'Answer in Japanese and be detailed.'})
                store.write('pet_settings', {'avatar': 'rin-tohsaka'})
                text = prompt_profile.render()
                self.assertIn('Japanese', text)
                self.assertIn('Rin Tohsaka', text)
                self.assertIn('requested language and response length', text)
                store.write('character_profiles', {'rin-tohsaka': 'Custom Rin'})
                self.assertIn('Custom Rin', prompt_profile.render())
                store.write('pet_settings', {'avatar': 'sparkle'})
                self.assertIn('mischievous', prompt_profile.render())
                self.assertNotIn('Custom Rin', prompt_profile.render())
                store.write('pet_settings', {'avatar': 'pixel-custom'})
                self.assertIn('Japanese', prompt_profile.render())
                self.assertNotIn('Character style', prompt_profile.render())

    def test_old_defaults_upgrade_without_overwriting_custom_profiles(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = ChatStore(tmp)
            with patch.object(prompt_profile, 'STORE', store):
                store.write('character_profiles', {
                    'castoria': prompt_profile.LEGACY_CHARACTERS['castoria'],
                    'rin-tohsaka': 'My own Rin',
                    'kurumi': '',
                })
                self.assertIn('Artoria Caster', prompt_profile.character('castoria'))
                self.assertEqual(prompt_profile.character('rin-tohsaka'), 'My own Rin')
                self.assertEqual(prompt_profile.character('kurumi'), '')
                self.assertEqual(store.read('character_profiles', {})['castoria'], prompt_profile.LEGACY_CHARACTERS['castoria'])
