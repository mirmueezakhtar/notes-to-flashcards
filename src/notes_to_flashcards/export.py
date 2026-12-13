"""Write cards as an Anki deck, Anki CSV, Quizlet text or JSON."""

from __future__ import annotations

import csv
import hashlib
import html
import io
import json
import os
import re

from .parser import CLOZE_RE, IMAGE_RE, Card, cloze_to_blank


class ExportError(Exception):
    pass


def md_to_html(text: str, base_dir: str = "", media: dict[str, str] | None = None) -> str:
    """Small markdown subset that is common in notes: bold, italic, code, lists, images, line breaks."""
    out_lines = []
    in_list = None
    for raw in text.splitlines():
        line = raw.rstrip()
        m_ul = re.match(r"^\s*[-*+]\s+(.*)", line)
        m_ol = re.match(r"^\s*\d+[.)]\s+(.*)", line)
        kind = "ul" if m_ul else "ol" if m_ol else None
        if kind != in_list:
            if in_list:
                out_lines.append(f"</{in_list}>")
            if kind:
                out_lines.append(f"<{kind}>")
            in_list = kind
        content = (m_ul or m_ol).group(1) if kind else line
        content = _inline(content, base_dir, media)
        out_lines.append(f"<li>{content}</li>" if kind else content + "<br>")
    if in_list:
        out_lines.append(f"</{in_list}>")
    result = "".join(out_lines)
    return re.sub(r"(<br>)+$", "", result)


def _inline(s: str, base_dir: str, media: dict[str, str] | None) -> str:
    codes: list[str] = []

    def keep_code(m):
        codes.append(f"<code>{html.escape(m.group(1))}</code>")
        return f"\x00{len(codes) - 1}\x00"

    s = re.sub(r"`([^`]+)`", keep_code, s)

    def image(m):
        src = m.group(2) or m.group(3)
        alt = m.group(1) or ""
        if re.match(r"https?://", src):
            return f'<img src="{html.escape(src)}" alt="{html.escape(alt)}">'
        path = os.path.normpath(os.path.join(base_dir, src))
        name = os.path.basename(src)
        if media is not None:
            media[name] = path
        return f'<img src="{html.escape(name)}" alt="{html.escape(alt)}">'

    images: list[str] = []

    def keep_image(m):
        images.append(image(m))
        return f"\x01{len(images) - 1}\x01"

    s = IMAGE_RE.sub(keep_image, s)
    # keep cloze markers intact while escaping the rest
    clozes: list[str] = []

    def keep_cloze(m):
        inner = html.escape(m.group(2))
        hint = f"::{html.escape(m.group(3))}" if m.group(3) else ""
        clozes.append(f"{{{{c{m.group(1)}::{inner}{hint}}}}}")
        return f"\x02{len(clozes) - 1}\x02"

    s = CLOZE_RE.sub(keep_cloze, s)
    s = html.escape(s, quote=False)
    s = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: f"<b>{m.group(1) or m.group(2)}</b>", s)
    s = re.sub(r"(?<![*\w])\*(?!\s)(.+?)(?<!\s)\*(?!\w)|(?<![_\w])_(?!\s)(.+?)(?<!\s)_(?!\w)",
               lambda m: f"<i>{m.group(1) or m.group(2)}</i>", s)
    s = re.sub(r"\x02(\d+)\x02", lambda m: clozes[int(m.group(1))], s)
    s = re.sub(r"\x01(\d+)\x01", lambda m: images[int(m.group(1))], s)
    s = re.sub(r"\x00(\d+)\x00", lambda m: codes[int(m.group(1))], s)
    return s


def plain(text: str) -> str:
    """Text for CSV/Quizlet: drop markdown symbols, keep image names in brackets."""
    t = IMAGE_RE.sub(lambda m: f"[image: {os.path.basename(m.group(2) or m.group(3))}]", text)
    # "__bold__" only when it wraps real text, so "____" blanks survive
    t = re.sub(r"\*\*(.+?)\*\*|__([^_\s][^_]*?)__", lambda m: m.group(1) or m.group(2), t)
    t = re.sub(r"`([^`]+)`", r"\1", t)
    return t.strip()


def _stable_id(*parts: str) -> int:
    # Anki needs ids that stay the same across exports so re-importing updates cards
    h = hashlib.sha1("|".join(parts).encode()).hexdigest()
    return int(h[:12], 16) % (1 << 31) + (1 << 30)


CSS = """.card { font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; font-size: 20px;
  text-align: center; color: #1b1b1b; background: #fff; line-height: 1.45; }
.card.nightMode { color: #eee; background: #1e1e1e; }
code { font-family: ui-monospace, Consolas, monospace; background: rgba(127,127,127,.15); padding: 0 4px; border-radius: 4px; }
ul, ol { display: inline-block; text-align: left; }
img { max-width: 100%; }
.cloze { font-weight: bold; color: #1d4ed8; }
.nightMode .cloze { color: #93c5fd; }
.tags { font-size: 12px; color: #888; margin-top: 18px; }"""


def write_apkg(cards: list[Card], path: str, deck_name: str, base_dirs: dict[str, str] | None = None) -> dict:
    try:
        import genanki
    except ImportError as exc:
        raise ExportError("writing .apkg needs genanki: pip install 'notes-to-flashcards[anki]' "
                          "(or use --format csv and import the CSV in Anki)") from exc

    base_dirs = base_dirs or {}
    basic = genanki.Model(
        _stable_id("notes-to-flashcards", "basic"), "notes-to-flashcards Basic",
        fields=[{"name": "Front"}, {"name": "Back"}, {"name": "Source"}],
        templates=[{"name": "Card 1", "qfmt": "{{Front}}",
                    "afmt": "{{FrontSide}}<hr id=answer>{{Back}}<div class=tags>{{Source}}</div>"}],
        css=CSS)
    reverse = genanki.Model(
        _stable_id("notes-to-flashcards", "reverse"), "notes-to-flashcards Basic and reversed",
        fields=[{"name": "Front"}, {"name": "Back"}, {"name": "Source"}],
        templates=[
            {"name": "Card 1", "qfmt": "{{Front}}", "afmt": "{{FrontSide}}<hr id=answer>{{Back}}"},
            {"name": "Card 2", "qfmt": "{{Back}}", "afmt": "{{FrontSide}}<hr id=answer>{{Front}}"},
        ], css=CSS)
    cloze = genanki.Model(
        _stable_id("notes-to-flashcards", "cloze"), "notes-to-flashcards Cloze",
        fields=[{"name": "Text"}, {"name": "Extra"}, {"name": "Source"}],
        templates=[{"name": "Cloze", "qfmt": "{{cloze:Text}}", "afmt": "{{cloze:Text}}<br>{{Extra}}"}],
        css=CSS, model_type=genanki.Model.CLOZE)

    deck = genanki.Deck(_stable_id("deck", deck_name), deck_name)
    media: dict[str, str] = {}
    for c in cards:
        base = base_dirs.get(c.source, os.path.dirname(c.source))
        src = f"{os.path.basename(c.source)}:{c.line}" if c.source else ""
        # Anki tags can't contain spaces
        tags = [t.replace(" ", "-") for t in c.tags]
        guid = genanki.guid_for(deck_name, c.kind, c.key())
        if c.kind == "cloze":
            note = genanki.Note(model=cloze, fields=[md_to_html(c.front, base, media), "", src], tags=tags, guid=guid)
        else:
            model = reverse if c.kind == "reverse" else basic
            note = genanki.Note(model=model, fields=[md_to_html(c.front, base, media), md_to_html(c.back, base, media), src],
                                tags=tags, guid=guid)
        deck.add_note(note)
    missing = [p for p in media.values() if not os.path.isfile(p)]
    pkg = genanki.Package(deck)
    pkg.media_files = [p for p in media.values() if os.path.isfile(p)]
    pkg.write_to_file(path)
    return {"notes": len(cards), "media": len(pkg.media_files), "missing_media": missing}


def write_csv(cards: list[Card]) -> str:
    """Anki's text import: one file, with header lines telling Anki the columns."""
    buf = io.StringIO()
    buf.write("#separator:tab\n#html:true\n#columns:Front\tBack\tTags\n#tags column:3\n")
    w = csv.writer(buf, delimiter="\t", lineterminator="\n")
    for c in cards:
        if c.kind == "cloze":
            continue
        w.writerow([md_to_html(c.front), md_to_html(c.back), " ".join(c.tags)])
    return buf.getvalue()


def write_cloze_csv(cards: list[Card]) -> str:
    buf = io.StringIO()
    buf.write("#separator:tab\n#html:true\n#notetype:Cloze\n#columns:Text\tBack Extra\tTags\n#tags column:3\n")
    w = csv.writer(buf, delimiter="\t", lineterminator="\n")
    for c in cards:
        if c.kind == "cloze":
            w.writerow([md_to_html(c.front), "", " ".join(c.tags)])
    return buf.getvalue()


def write_quizlet(cards: list[Card], term_sep: str = "\t", card_sep: str = "\n") -> str:
    """Quizlet's import box: term, separator, definition. Clozes become fill-in-the-blank."""
    rows = []
    for c in cards:
        if c.kind == "cloze":
            front, back = cloze_to_blank(c.front)
        else:
            front, back = c.front, c.back
        f = plain(front).replace(term_sep, " ").replace(card_sep, " ")
        b = plain(back).replace(term_sep, " ").replace(card_sep, " ")
        rows.append(f"{f}{term_sep}{b}")
    return card_sep.join(rows) + ("\n" if card_sep == "\n" else "")


def write_json(cards: list[Card]) -> str:
    return json.dumps([{"kind": c.kind, "front": c.front, "back": c.back, "tags": c.tags,
                        "source": c.source, "line": c.line, "images": c.images} for c in cards],
                      indent=2, ensure_ascii=False)
