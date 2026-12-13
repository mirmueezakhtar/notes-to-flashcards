import json
import sqlite3
import zipfile
from pathlib import Path

import pytest

from notes_to_flashcards import ParseOptions, dedupe, parse_markdown
from notes_to_flashcards.cli import main
from notes_to_flashcards.export import md_to_html, plain, write_csv, write_quizlet
from notes_to_flashcards.parser import cloze_to_blank

EX = Path(__file__).resolve().parent.parent / "examples"


def cards(text, **kw):
    return parse_markdown(text, "notes.md", ParseOptions(**kw))


def test_qa_pairs_multiline_answer():
    c = cards("Q: What is RAM?\nA: Volatile memory\nused by running programs\n\nQ: Next?\nA: Yes")
    assert [(x.front, x.back) for x in c] == [("What is RAM?", "Volatile memory\nused by running programs"), ("Next?", "Yes")]


def test_bold_question_labels():
    c = cards("**Q:** Capital of Pakistan?\n**A:** Islamabad")
    assert c[0].front == "Capital of Pakistan?" and c[0].back == "Islamabad"


def test_term_definition_and_reverse():
    c = cards("- CPU :: Central processing unit\nPort 22 ::: SSH")
    assert [(x.kind, x.front, x.back) for x in c] == [("basic", "CPU", "Central processing unit"), ("reverse", "Port 22", "SSH")]


def test_inline_code_and_urls_are_not_cards():
    c = cards("Use `a::b` in C++ for scope.\nSee https://example.com for more.\n")
    assert c == []


def test_cloze_paragraph_and_highlights():
    c = cards("The {{c1::mitochondria}} is the\npowerhouse of the cell.\n\n==Water== boils at ==100 C==.", highlight_cloze=True)
    assert c[0].kind == "cloze" and "powerhouse" in c[0].front
    assert c[1].front == "{{c1::Water}} boils at {{c2::100 C}}."
    assert cards("==not a card==") == []


def test_question_headings():
    c = cards("# Net\n## What does ARP do?\nMaps IP addresses to MAC addresses.\n## Other\ntext")
    assert c[0].front == "What does ARP do?" and c[0].back.startswith("Maps IP")
    assert cards("## Why?\nBecause.", question_headings=False) == []


def test_heading_tags_and_inline_tags():
    c = cards("# Operating Systems\n## Process Scheduling\nRound robin :: Each process gets a time slice #exam")
    assert c[0].tags == ["operating-systems::process-scheduling", "exam"]
    assert c[0].back == "Each process gets a time slice"
    assert cards("# A\nx :: y", heading_tags=False)[0].tags == ["notes"]


def test_code_blocks_are_skipped():
    assert cards("```\nkey :: value\n```\n") == []


def test_dedupe_ignores_case_and_formatting():
    c = cards("**TCP** :: one\ntcp :: two\nUDP :: three")
    kept, dupes = dedupe(c)
    assert [x.back for x in kept] == ["one", "three"] and len(dupes) == 1


def test_images_are_collected():
    c = cards("Q: Diagram?\nA: ![net](img/net.png) and ![web](https://x.org/a.png)\n\nQ: Obsidian?\nA: ![[pic.jpg]]")
    assert c[0].images == ["img/net.png"] and c[1].images == ["pic.jpg"]


def test_markdown_to_html():
    media = {}
    h = md_to_html("**bold** and *it* and `a<b>`\n- one\n- two\n![x](img/p.png)", "/notes", media)
    assert "<b>bold</b>" in h and "<i>it</i>" in h and "<code>a&lt;b&gt;</code>" in h
    assert "<ul><li>one</li><li>two</li></ul>" in h
    assert '<img src="p.png"' in h and media["p.png"].endswith("p.png")
    assert md_to_html("{{c1::a<b}}") == "{{c1::a&lt;b}}"


def test_quizlet_and_blank():
    assert cloze_to_blank("The {{c1::sun}} is {{c2::hot::temp}}") == ("The ____ is ____ (temp)", "sun; hot")
    c = cards("A :: first\nline\n\nB :: second")
    out = write_quizlet(c)
    assert out.splitlines()[0] == "A\tfirst"
    assert plain("__x__ and ____") == "x and ____"


def test_anki_csv_header():
    out = write_csv(cards("A :: b"))
    assert out.startswith("#separator:tab\n#html:true\n")


def test_cli_apkg(tmp_path, capsys):
    pytest.importorskip("genanki")
    out = tmp_path / "d.apkg"
    assert main([str(EX), "--highlights", "-o", str(out), "--deck", "Test"]) == 0
    assert "12 cards" in capsys.readouterr().out
    with zipfile.ZipFile(out) as z:
        z.extract("collection.anki2", tmp_path)
        assert json.loads(z.read("media")) == {"0": "handshake.svg"}
    db = sqlite3.connect(tmp_path / "collection.anki2")
    assert db.execute("select count(*) from notes").fetchone()[0] == 12
    assert db.execute("select count(*) from cards").fetchone()[0] == 16


def test_cli_stable_ids(tmp_path):
    pytest.importorskip("genanki")
    guids = []
    for name in ("a.apkg", "b.apkg"):
        main([str(EX / "biology.md"), "-o", str(tmp_path / name), "--deck", "Bio"])
        with zipfile.ZipFile(tmp_path / name) as z:
            (tmp_path / name).with_suffix(".db").write_bytes(z.read("collection.anki2"))
        db = sqlite3.connect(tmp_path / name.replace(".apkg", ".db"))
        guids.append(sorted(r[0] for r in db.execute("select guid from notes")))
    assert guids[0] == guids[1]


def test_cli_other_formats_and_errors(tmp_path, capsys):
    assert main([str(EX / "networks.md"), "-o", str(tmp_path / "c.csv")]) == 0
    assert (tmp_path / "c-cloze.csv").exists()
    assert main([str(EX / "networks.md"), "-o", str(tmp_path / "q.txt")]) == 0
    assert main([str(EX / "networks.md"), "-f", "json", "-o", str(tmp_path / "c.json")]) == 0
    assert len(json.loads((tmp_path / "c.json").read_text(encoding="utf-8"))) == 8
    assert main([str(tmp_path / "missing.md")]) == 2
    empty = tmp_path / "empty.md"
    empty.write_text("just some text")
    assert main([str(empty), "--list"]) == 1
