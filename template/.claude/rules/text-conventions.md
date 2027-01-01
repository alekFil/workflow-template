# text-conventions

Two rules for all text in the repository: prose in `.md` files, code comments, commit
messages, docstrings, user-facing strings and replies in chat.

- The letter «ё» is not used in Russian text: «еще», «все», «берет».
- En dash (–, U+2013) only, never em dash (—, U+2014). This file is the only place
  in the repository that quotes the forbidden character.

## Judgment notes

- Quoted external output, sample payloads, fixture data and data files keep their
  dashes.
- Text imported from another repository is converted on import (em dash → en dash).
- A hyphen `-` stays a hyphen: compound words, list markers, CLI flags.
- In an edited file, flag an em dash in the surrounding context too.
