# Changelog

## 1.0.0 (2026-12-13)

First release.

- Card syntax: Q/A pairs, `term :: definition`, two-way `:::`, cloze `{{c1::...}}`, `==highlights==`, question headings
- Tags from heading paths (nested `a::b`) and inline `#tags`
- Images from markdown and Obsidian syntax packed into the deck
- Duplicate detection with file and line
- Anki `.apkg` with stable GUIDs so re-imports update cards, Anki CSV with header lines, Quizlet text, JSON
- `--list` preview and folder/glob input
- 16 tests, CI on Linux and Windows
