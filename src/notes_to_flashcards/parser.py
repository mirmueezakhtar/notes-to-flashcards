"""Find flashcards in markdown notes."""

from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass, field

CLOZE_RE = re.compile(r"\{\{c(\d+)::(.+?)(?:::(.+?))?\}\}", re.S)
HIGHLIGHT_RE = re.compile(r"==(.+?)==")
IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)|!\[\[([^\]|]+)(?:\|[^\]]*)?\]\]")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
TERM_RE = re.compile(r"^\s*(?:[-*+]\s+)?(.+?)\s*(:::|::)\s*(.+?)\s*$")
Q_RE = re.compile(r"^\s*(?:[-*+]\s+)?(?:\*\*)?(Q|Question)(?:\*\*)?\s*[:.)]\s*(?:\*\*)?\s*(.*)$", re.I)
A_RE = re.compile(r"^\s*(?:[-*+]\s+)?(?:\*\*)?(A|Answer|Ans)(?:\*\*)?\s*[:.)]\s*(?:\*\*)?\s*(.*)$", re.I)
INLINE_TAG_RE = re.compile(r"(?<![\w/&])#([A-Za-z][\w/-]*)")
FENCE_RE = re.compile(r"^\s*(```|~~~)")


@dataclass
class Card:
    kind: str  # basic, reverse, cloze
    front: str
    back: str = ""
    tags: list[str] = field(default_factory=list)
    source: str = ""
    line: int = 0
    images: list[str] = field(default_factory=list)  # paths relative to the note

    def key(self) -> str:
        """Normalized text used to find duplicates."""
        t = unicodedata.normalize("NFKC", self.front).lower()
        t = re.sub(r"[*_`>#]", "", t)
        return re.sub(r"\s+", " ", t).strip()


def _tag(text: str) -> str:
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode() or text
    t = re.sub(r"[^\w\s-]", "", t).strip().lower()
    return re.sub(r"[\s_]+", "-", t)[:40]


def _images(text: str) -> list[str]:
    out = []
    for m in IMAGE_RE.finditer(text):
        src = m.group(2) or m.group(3)
        if src and not re.match(r"https?://", src):
            out.append(src)
    return out


@dataclass
class ParseOptions:
    heading_tags: bool = True
    highlight_cloze: bool = False  # ==text== becomes a cloze
    question_headings: bool = True  # "## What is TCP?" + paragraph
    extra_tags: list[str] = field(default_factory=list)


def parse_markdown(text: str, source: str = "", opts: ParseOptions | None = None) -> list[Card]:
    opts = opts or ParseOptions()
    cards: list[Card] = []
    lines = text.splitlines()
    heading_stack: list[tuple[int, str]] = []
    file_tag = _tag(os.path.splitext(os.path.basename(source))[0]) if source else ""
    in_code = False
    i = 0

    def tags_here(extra_line: str = "") -> list[str]:
        tags = list(opts.extra_tags)
        if opts.heading_tags:
            path = [_tag(h) for _, h in heading_stack if _tag(h)]
            if path:
                tags.append("::".join(path))  # Anki shows "a::b" as nested tags
        tags += [t.lower() for t in INLINE_TAG_RE.findall(extra_line)]
        return list(dict.fromkeys(t for t in tags if t))

    def strip_tags(s: str) -> str:
        return INLINE_TAG_RE.sub("", s).strip()

    while i < len(lines):
        line = lines[i]
        if FENCE_RE.match(line):
            in_code = not in_code
            i += 1
            continue
        if in_code:
            i += 1
            continue

        h = HEADING_RE.match(line)
        if h:
            level, title = len(h.group(1)), h.group(2).strip()
            heading_stack = [(lv, t) for lv, t in heading_stack if lv < level]
            # "## What does DNS do?" followed by a paragraph is a question card
            if opts.question_headings and title.endswith("?") and level >= 2:
                body, j = [], i + 1
                while j < len(lines) and not HEADING_RE.match(lines[j]):
                    body.append(lines[j])
                    j += 1
                answer = "\n".join(body).strip()
                if answer and not any(Q_RE.match(b) or TERM_RE.match(b) or CLOZE_RE.search(b) for b in body):
                    cards.append(Card("basic", strip_tags(title), answer, tags_here(title), source, i + 1, _images(answer)))
                    i = j
                    continue
            heading_stack.append((level, title))
            i += 1
            continue

        q = Q_RE.match(line)
        if q:
            question = [q.group(2)]
            j = i + 1
            while j < len(lines) and not A_RE.match(lines[j]) and lines[j].strip() and not Q_RE.match(lines[j]):
                question.append(lines[j])
                j += 1
            if j < len(lines) and A_RE.match(lines[j]):
                answer = [A_RE.match(lines[j]).group(2)]
                k = j + 1
                while k < len(lines) and lines[k].strip() and not Q_RE.match(lines[k]) and not HEADING_RE.match(lines[k]):
                    answer.append(lines[k])
                    k += 1
                front = "\n".join(question).strip()
                back = "\n".join(answer).strip()
                if front and back:
                    cards.append(Card("basic", strip_tags(front), strip_tags(back), tags_here(front + " " + back),
                                      source, i + 1, _images(front + back)))
                i = k
                continue

        text_line = line
        if opts.highlight_cloze and HIGHLIGHT_RE.search(text_line):
            n = iter(range(1, 100))
            text_line = HIGHLIGHT_RE.sub(lambda m: f"{{{{c{next(n)}::{m.group(1)}}}}}", text_line)
        if CLOZE_RE.search(text_line):
            # a cloze can span a paragraph; collect the whole paragraph
            para, j = [text_line], i + 1
            while j < len(lines) and lines[j].strip() and not HEADING_RE.match(lines[j]) and not TERM_RE.match(lines[j]):
                para.append(lines[j])
                j += 1
            body = "\n".join(para).strip()
            body = re.sub(r"^\s*[-*+]\s+", "", body)
            cards.append(Card("cloze", strip_tags(body), "", tags_here(body), source, i + 1, _images(body)))
            i = j
            continue

        # "::" inside `inline code` is just text, not a card separator
        t = TERM_RE.match(line) if TERM_RE.match(re.sub(r"`[^`]*`", "", line)) else None
        if t and "{{" not in line and not re.match(r"^\s*https?$", t.group(1)) and "://" not in t.group(1)[-3:]:
            term, sep, definition = t.group(1), t.group(2), t.group(3)
            kind = "reverse" if sep == ":::" else "basic"
            cards.append(Card(kind, strip_tags(term), strip_tags(definition), tags_here(line), source, i + 1,
                              _images(term + definition)))
        i += 1

    if file_tag and not opts.heading_tags:
        for c in cards:
            c.tags.append(file_tag)
    return cards


def dedupe(cards: list[Card]) -> tuple[list[Card], list[tuple[Card, Card]]]:
    """Keep the first card for each front; return (kept, [(duplicate, original)])."""
    seen: dict[tuple[str, str], Card] = {}
    kept, dupes = [], []
    for c in cards:
        k = (c.kind if c.kind == "cloze" else "basic", c.key())
        if k in seen:
            dupes.append((c, seen[k]))
            continue
        seen[k] = c
        kept.append(c)
    return kept, dupes


def cloze_to_blank(text: str) -> tuple[str, str]:
    """For apps without cloze support: 'The {{c1::sun}} is hot' -> ('The ____ is hot', 'sun')."""
    answers = []

    def repl(m):
        answers.append(m.group(2))
        return "____" + (f" ({m.group(3)})" if m.group(3) else "")

    return CLOZE_RE.sub(repl, text), "; ".join(answers)
