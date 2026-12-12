# Chibi Pet

A desktop AI companion extracted from Quasar Desktop: animated character avatars, a Quickshell overlay, chat and voice, configurable model backends, and a plugin and integration framework.

**Project snapshot:** this currently targets the author's Arch Linux, Hyprland and Quasar setup. Standalone installation and portability are not yet implemented or verified. Some provider and plugin features require separately configured services and credentials.

## Contents

- `config/quickshell/chibi-pet/` — overlay, daemon, voice, integrations, bundled sprites and tests.
- `data/default-avatars/` — bundled custom characters, outfits and animation frames.
- `config/systemd/user/chibi-pet.service` — user service used by the desktop configuration.
- `integration/quasar/leftcenter/` — pet-related settings components from the Quasar panel; they depend on the rest of Quasar and are provided for context.

The complete desktop distribution, including the pet, is in the companion Quasar Desktop repository. This repository is a separate snapshot; changes are not automatically synchronized.

User chats, credentials and local runtime state are not included. Original project code is licensed under MIT; third-party assets and recognizable characters may have separate rights.
