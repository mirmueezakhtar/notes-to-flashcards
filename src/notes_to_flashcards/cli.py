"""Command line interface."""

from __future__ import annotations

import argparse
import glob
import os
import sys
from collections import Counter

from . import __version__
from .export import ExportError, write_apkg, write_cloze_csv, write_csv, write_json, write_quizlet
from .parser import ParseOptions, dedupe, parse_markdown


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="notes-to-flashcards",
        description="Turn markdown notes into Anki decks, Anki CSV or Quizlet cards.",
        epilog="card formats in your notes:\n"
               "  Q: question / A: answer        basic card\n"
               "  term :: definition             basic card\n"
               "  term ::: definition            card in both directions\n"
               "  text with {{c1::cloze}}         cloze card (==highlights== too with --highlights)\n"
               "  ## A heading ending in ?       the paragraph under it is the answer\n\n"
               "examples:\n"
               "  notes-to-flashcards notes/*.md -o networks.apkg --deck \"CN Midterm\"\n"
               "  notes-to-flashcards notes/ -f quizlet -o quizlet.txt\n"
               "  notes-to-flashcards notes.md --list",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("inputs", nargs="+", help="markdown files or folders")
    p.add_argument("-o", "--output", help="output file (format guessed from .apkg/.csv/.txt/.json)")
    p.add_argument("-f", "--format", choices=["apkg", "csv", "quizlet", "json"], help="output format")
    p.add_argument("--deck", help="Anki deck name (default: folder or file name)")
    p.add_argument("--tag", action="append", default=[], help="extra tag for every card (repeatable)")
    p.add_argument("--no-heading-tags", action="store_true", help="don't turn headings into tags")
    p.add_argument("--highlights", action="store_true", help="turn ==highlighted== text into cloze deletions")
    p.add_argument("--no-question-headings", action="store_true", help="don't make cards from '## ...?' headings")
    p.add_argument("--keep-duplicates", action="store_true", help="don't drop cards with the same front")
    p.add_argument("--term-sep", default="\\t", help="Quizlet: between term and definition (default tab)")
    p.add_argument("--card-sep", default="\\n", help="Quizlet: between cards (default new line)")
    p.add_argument("--list", action="store_true", help="just print the cards that were found")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def collect(inputs: list[str]) -> list[str]:
    files = []
    for item in inputs:
        if os.path.isdir(item):
            for root, _, names in os.walk(item):
                files += [os.path.join(root, n) for n in sorted(names) if n.lower().endswith((".md", ".markdown", ".txt"))]
        elif any(ch in item for ch in "*?["):
            files += sorted(glob.glob(item, recursive=True))
        else:
            files.append(item)
    return list(dict.fromkeys(files))


def _unescape(s: str) -> str:
    return s.encode().decode("unicode_escape")


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    files = collect(args.inputs)
    missing = [f for f in files if not os.path.isfile(f)]
    if missing:
        print(f"error: not found: {', '.join(missing)}", file=sys.stderr)
        return 2
    if not files:
        print("error: no markdown files found", file=sys.stderr)
        return 2

    opts = ParseOptions(heading_tags=not args.no_heading_tags, highlight_cloze=args.highlights,
                        question_headings=not args.no_question_headings, extra_tags=args.tag)
    cards = []
    for f in files:
        with open(f, encoding="utf-8-sig", errors="replace") as fh:
            cards += parse_markdown(fh.read(), f, opts)

    dupes = []
    if not args.keep_duplicates:
        cards, dupes = dedupe(cards)
    for dup, orig in dupes:
        print(f"skipped duplicate: {dup.source}:{dup.line} \"{dup.front[:50]}\" (same as {orig.source}:{orig.line})",
              file=sys.stderr)
    if not cards:
        print("error: no cards found. Use 'Q:'/'A:', 'term :: definition' or {{c1::cloze}} in your notes "
              "(see --help)", file=sys.stderr)
        return 1

    kinds = Counter(c.kind for c in cards)
    summary = f"{len(cards)} cards ({kinds['basic']} basic, {kinds['reverse']} two-way, {kinds['cloze']} cloze) from {len(files)} file(s)"

    if args.list:
        for c in cards:
            back = f"  ->  {c.back}" if c.back else ""
            print(f"[{c.kind}] {c.front}{back}".replace("\n", " ") + (f"   #{' #'.join(c.tags)}" if c.tags else ""))
        print(summary, file=sys.stderr)
        return 0

    fmt = args.format
    if not fmt and args.output:
        ext = os.path.splitext(args.output)[1].lower()
        fmt = {".apkg": "apkg", ".csv": "csv", ".tsv": "csv", ".txt": "quizlet", ".json": "json"}.get(ext)
    fmt = fmt or "apkg"
    out = args.output or {"apkg": "deck.apkg", "csv": "cards.csv", "quizlet": "quizlet.txt", "json": "cards.json"}[fmt]

    try:
        if fmt == "apkg":
            deck = args.deck or os.path.splitext(os.path.basename(os.path.normpath(args.inputs[0])))[0] or "Notes"
            info = write_apkg(cards, out, deck)
            print(f"wrote {out}: deck \"{deck}\", {summary}, {info['media']} image(s)")
            for m in info["missing_media"]:
                print(f"warning: image not found: {m}", file=sys.stderr)
        elif fmt == "csv":
            with open(out, "w", encoding="utf-8", newline="") as fh:
                fh.write(write_csv(cards))
            msg = f"wrote {out}"
            if kinds["cloze"]:
                cloze_out = os.path.splitext(out)[0] + "-cloze" + os.path.splitext(out)[1]
                with open(cloze_out, "w", encoding="utf-8", newline="") as fh:
                    fh.write(write_cloze_csv(cards))
                msg += f" and {cloze_out}"
            print(f"{msg}: {summary}. Import in Anki with File > Import.")
        elif fmt == "quizlet":
            with open(out, "w", encoding="utf-8", newline="") as fh:
                fh.write(write_quizlet(cards, _unescape(args.term_sep), _unescape(args.card_sep)))
            print(f"wrote {out}: {summary}. Paste it into Quizlet's Import box.")
        else:
            with open(out, "w", encoding="utf-8") as fh:
                fh.write(write_json(cards))
            print(f"wrote {out}: {summary}")
    except ExportError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


def run() -> int:
    try:
        return main()
    except BrokenPipeError:
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, sys.stdout.fileno())
        return 0


if __name__ == "__main__":
    sys.exit(run())
