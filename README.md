# notes-to-flashcards

[![tests](https://github.com/mirmueezakhtar/notes-to-flashcards/actions/workflows/tests.yml/badge.svg)](https://github.com/mirmueezakhtar/notes-to-flashcards/actions/workflows/tests.yml)

Write flashcards inside your normal markdown notes (Obsidian, VS Code, Notion export, anything), then turn the whole folder into an **Anki deck** (`.apkg` with images), an **Anki CSV**, or a **Quizlet** import in one command. Run it again after editing your notes and Anki updates the existing cards instead of making duplicates.

## Why I made it

Before exams I write notes in markdown anyway. Copying 200 question/answer pairs into Anki by hand is the part nobody does, so the notes never turn into revision. I wanted to mark cards with a tiny bit of syntax while writing and get a deck out of it the night before the paper.

## The syntax

```markdown
# Computer Networks
## Transport layer

Q: What are the three steps of the TCP handshake?
A: SYN, SYN-ACK, ACK.
![three way handshake](img/handshake.svg)

TCP :: Connection oriented, reliable, ordered byte stream
UDP :: Connectionless, no delivery guarantee #exam
Port 443 ::: HTTPS

The {{c1::transport}} layer provides end-to-end delivery.

## What does DNS do?
It turns a domain name into an IP address.
```

| You write | You get |
|---|---|
| `Q: ...` then `A: ...` (answers can span lines, `**Q:**` works too) | basic card |
| `term :: definition` (also in a `- list`) | basic card |
| `term ::: definition` | two cards, one each way |
| `{{c1::text}}` or `{{c1::text::hint}}` anywhere in a paragraph | cloze card |
| `==highlight==` with `--highlights` | cloze card |
| `## A heading that ends with ?` and a paragraph under it | basic card |
| `# Heading` / `## Sub heading` above a card | tag `heading::sub-heading` (nested in Anki) |
| `#exam` in the card line | tag `exam` |
| `![alt](path.png)` or Obsidian `![[path.png]]` | image packed into the deck |

Code blocks are ignored, and `::` inside `inline code` or URLs never makes a card.

## Install

```bash
pip install "notes-to-flashcards[anki] @ git+https://github.com/mirmueezakhtar/notes-to-flashcards"
```

The `[anki]` extra pulls in `genanki` for `.apkg` output. CSV, Quizlet and JSON need nothing extra. Python 3.10+.

## Usage

See what it finds before making a deck:

```
$ notes-to-flashcards examples/networks.md --list
skipped duplicate: networks.md:33 "TCP" (same as networks.md:17)
[basic] How many layers does the OSI model have?  ->  Seven: physical, data link, network, transport, session, presentation, application.   #computer-networks::osi-model
[basic] Which layer is responsible for routing?  ->  The network layer (layer 3).   #computer-networks::osi-model
[cloze] The {{c1::transport}} layer provides end-to-end delivery, and TCP adds {{c2::reliability::what TCP guarantees}} on top of IP.   #computer-networks::osi-model
...
```

Make an Anki deck from a whole folder:

```
$ notes-to-flashcards examples --highlights -o cs-bio.apkg --deck "CN and Bio"
skipped duplicate: examples/networks.md:33 "TCP" (same as examples/networks.md:17)
wrote cs-bio.apkg: deck "CN and Bio", 12 cards (8 basic, 1 two-way, 3 cloze) from 2 file(s), 1 image(s)
```

Double-click the `.apkg` (or File > Import in Anki). Those 12 notes become 16 cards, because two-way notes and each cloze number make their own card.

Quizlet: write a `.txt` and paste it into Quizlet's *Import* box (tab between term and definition, one card per line). Cloze cards become fill-in-the-blank: `____ absorbs mostly ____ light.` with the answer `Chlorophyll; red and blue`.

```bash
notes-to-flashcards notes/ -o quizlet.txt
notes-to-flashcards notes/ -o cards.csv      # Anki text import, cloze cards go to cards-cloze.csv
notes-to-flashcards notes/ -f json -o cards.json
```

### Options

| Option | Meaning |
|---|---|
| `-o FILE` | Output file. Format from the extension: `.apkg`, `.csv`/`.tsv`, `.txt` (Quizlet), `.json`. |
| `-f apkg\|csv\|quizlet\|json` | Force a format. |
| `--deck NAME` | Anki deck name (default: folder or file name). |
| `--tag T` | Add a tag to every card. Repeatable. |
| `--highlights` | `==text==` becomes a cloze. |
| `--no-heading-tags` | Tag by file name instead of headings. |
| `--no-question-headings` | Don't make cards from `## ...?` headings. |
| `--keep-duplicates` | Keep cards with the same front. |
| `--term-sep`, `--card-sep` | Quizlet separators (default tab and new line). |
| `--list` | Print the cards and stop. |

## How it works

- **Parsing** goes line by line with a stack of the current headings. Fenced code blocks are skipped. Each line is checked for a Q/A pair, then a cloze (the whole paragraph is the card), then `term :: definition`.
- **Duplicates**: fronts are compared after lowercasing and removing markdown symbols, so `**TCP**` and `tcp` are the same card. The first one wins and the skipped ones are printed with file and line.
- **Anki deck**: three note types (Basic, Basic and reversed, Cloze) with a clean template and dark mode CSS. Each note's GUID is built from the deck name and the card front, so exporting again and importing updates your existing cards and keeps your review history. The `Source` field keeps `file.md:line` so you can find the note again.
- **Images**: relative image paths are resolved from the note's folder and packed into the `.apkg`. Missing images are reported.
- **Markdown in cards**: bold, italic, inline code, lists and images are converted to HTML; everything else is escaped.

## Compared to other tools

- **Obsidian_to_Anki** plugin syncs straight into a running Anki through AnkiConnect. It's great inside Obsidian, but needs Anki open with an add-on. This tool is a plain CLI that works with any editor and outputs files, including for Quizlet.
- **Anki's own CSV import** works if your notes are already a table. This tool reads normal notes where the cards sit between paragraphs.

## Limitations

- The markdown to HTML conversion is basic: no tables, nested lists or LaTeX (MathJax `\( \)` text is passed through as is, so Anki can still render it).
- If you change a card's front text, Anki sees a new card (the old one stays in Anki until you delete it).
- Quizlet has no cloze cards, so they become fill-in-the-blank.

## Project layout

```
src/notes_to_flashcards/
  parser.py   finding cards, tags, images, duplicates
  export.py   markdown to HTML, .apkg, Anki CSV, Quizlet, JSON
  cli.py
examples/     networks.md and biology.md with an image
tests/
```

## Tests

```bash
pip install -e ".[anki]" pytest
pytest -q
```

16 tests cover every card syntax, inline code and URL false positives, code blocks, tags, duplicates, images, the HTML conversion, Quizlet blanks, a real `.apkg` (opened with SQLite to count notes, cards and media) and stable GUIDs across exports.

## Things I want to add

- AnkiConnect mode to push cards into a running Anki
- Table rows as cards (`| term | definition |`)
- Image occlusion from SVG layers
- A watch mode that rebuilds the deck when notes change

## License

MIT
