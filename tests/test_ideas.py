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
        tweet("602", "u2", "This notes app still cannot export markdown.", likes=14, replies=5),
        tweet("603", "u3", "Anyone solved offline search in a notes app?", likes=11, replies=6),
        tweet("604", "u4", "Notes app search keeps missing titles. Annoying bug.", likes=9, replies=3),
        tweet("605", "u5", "Shipped a tiny notes app theme pack today.", likes=7, replies=1),
        tweet("606", "u1", "Giveaway time: RT to win a notebook.", likes=80, replies=30),
        tweet("607", "u5", "Bank hack headline with no mention of the topic.", likes=90, replies=20),
    ]
    return dump_search(tmp_path / "ideas.json", tweets, users)


def test_ideas_returns_topic_matched_candidates(tmp_path, store_home, frozen_now):
    path = _ideas_file(tmp_path)
    posts, _ = load_files([path])
    picked, matched = collect_ideas(
        posts, topic="notes app", limit=4, seen=set(), now=NOW
    )
    texts = " ".join(post.text.lower() for post in picked)
    authors = [post.author_id for post in picked]
    assert matched == 5
    assert "giveaway" not in texts
    assert "bank hack" not in texts
    assert len(authors) == len(set(authors))
    assert all("notes" in post.text.lower() and "app" in post.text.lower() for post in picked)


def test_ideas_cli_output(tmp_path, store_home, frozen_now, capsys):
    path = _ideas_file(tmp_path)
    code = main(["ideas", str(path), "--topic", "notes app", "--limit", "3"])
    assert code == 0
    out = capsys.readouterr().out
    assert "WilsScout ideas" in out
    assert "Matched: 5 of 7" in out
    assert "Themes:" not in out
    assert "question" not in out
    assert "complaint" not in out
    assert "Raw:" in out
    assert "Giveaway" not in out
    assert "Bank hack" not in out
