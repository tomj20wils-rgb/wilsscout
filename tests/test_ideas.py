from __future__ import annotations

from tests.conftest import NOW, dump_search, tweet, user
from wilsscout.cli import main
from wilsscout.parse import load_files
from wilsscout.rank import collect_ideas


def _ideas_file(tmp_path):
    users = [
        user("u1", "nimbus_notes", 2400),
        user("u2", "kettle_and_code", 1800),
        user("u3", "pixel_orchard", 9200),
        user("u4", "moss_and_mutex", 5100),
        user("u5", "lantern_lab", 3300),
    ]
    tweets = [
        tweet("601", "u1", "Why is export still broken in every notes app?", likes=20, replies=8),
        tweet("602", "u2", "Export is broken for me too. Wish markdown just worked.", likes=14, replies=5),
        tweet("603", "u3", "Anyone solved offline search in a notes app?", likes=11, replies=6),
        tweet("604", "u4", "Offline search keeps missing titles. Annoying bug.", likes=9, replies=3),
        tweet("605", "u5", "Shipped a tiny notes theme pack today.", likes=7, replies=1),
        tweet(
            "606",
            "u1",
            "Giveaway time: RT to win a notebook.",
            likes=80,
            replies=30,
        ),
    ]
    return dump_search(tmp_path / "ideas.json", tweets, users)


def test_ideas_themes_favour_questions_and_complaints(tmp_path, store_home, frozen_now):
    path = _ideas_file(tmp_path)
    posts, _ = load_files([path])
    themes, picked = collect_ideas(
        posts, topic="notes app", limit=4, seen=set(), now=NOW
    )
    terms = [term for term, _ in themes]
    assert any("export" in term or "broken" in term or "offline" in term for term in terms)
    counts = dict(themes)
    assert max(counts.values()) >= 2
    texts = " ".join(post.text.lower() for post in picked)
    assert "giveaway" not in texts
    assert any("?" in post.text or "broken" in post.text.lower() for post in picked[:2])


def test_ideas_cli_output(tmp_path, store_home, frozen_now, capsys):
    path = _ideas_file(tmp_path)
    code = main(["ideas", str(path), "--topic", "notes app", "--limit", "3"])
    assert code == 0
    out = capsys.readouterr().out
    assert "WilsScout ideas" in out
    assert "Themes:" in out
    assert "Representative posts:" in out
    assert "Raw:" in out
    assert "Giveaway" not in out
