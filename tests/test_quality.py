from __future__ import annotations

from tests.conftest import NOW, dump_search, tweet, user
from wilsscout.cli import main
from wilsscout.output import format_post
from wilsscout.parse import load_files
from wilsscout.rank import collect_ideas, rank_replies
from wilsscout.textutil import is_spam, matches_topic, reach_score, topic_relevance


def test_networking_bait_is_spam():
    samples = [
        "Let's connect if you build tools.",
        "New here #letsconnect",
        "Looking to connect with builders.",
        "Introduce yourself below.",
        "Let's grow together this year.",
        "Drop your favourite stack.",
        "Follow me for daily notes.",
        "If you're into local-first tools, connect.",
        "Comment STACK and I'll DM the checklist.",
    ]
    for text in samples:
        assert is_spam(text), text
    assert not is_spam("Has anyone tried local-first notes on a train?")


def test_replies_and_ideas_drop_networking_bait(tmp_path, store_home, frozen_now):
    users = [
        user("u1", "nimbus_notes", 2400),
        user("u2", "kettle_and_code", 1800),
        user("u3", "connect_carl", 9000),
    ]
    tweets = [
        tweet("901", "u1", "Anyone else find local-first notes crawl on hotel wifi?", likes=22, replies=6),
        tweet("902", "u2", "Local-first notes export is still a maze.", likes=18, replies=4),
        tweet("903", "u3", "Let's connect and grow together. Drop your handle.", likes=80, replies=40),
    ]
    path = dump_search(tmp_path / "bait.json", tweets, users)
    posts, _ = load_files([path])
    picked, _ = rank_replies(
        posts,
        topic="local-first notes",
        limit=5,
        min_followers=500,
        max_age_hours=24,
        exclude=[],
        seen=set(),
        now=NOW,
        min_likes=5,
    )
    assert "903" not in [post.id for post in picked]
    ideas, _ = collect_ideas(posts, topic="local-first notes", limit=5, seen=set(), now=NOW)
    assert "903" not in [post.id for post in ideas]


def test_topic_match_requires_phrase_or_all_words():
    assert matches_topic("Trying AI agents on a long task.", "AI agents")
    assert matches_topic("This AI agent keeps losing context.", "AI agents")
    assert matches_topic("Local first notes on a train.", "local-first notes")
    assert matches_topic("A note about agentic workflows today.", "AI agents, agentic workflows")
    assert not matches_topic("Secret agents of chaos met in the lobby.", "AI agents")
    assert not matches_topic("Bank hack headline rattles the market.", "AI agents")
    assert not matches_topic("See https://t.co/abc123 for the filing.", "AI agents")


def test_off_topic_posts_are_not_used_as_fallback(tmp_path, store_home, frozen_now, capsys):
    users = [
        user("u1", "nimbus_notes", 2400),
        user("u2", "headline_harry", 80000),
    ]
    path = dump_search(
        tmp_path / "offtopic.json",
        [
            tweet("981", "u1", "AI agents still forget the last tool call.", likes=24, replies=5),
            tweet("982", "u2", "Bank hack headline rattles the market overnight.", likes=400, replies=80),
        ],
        users,
    )
    posts, _ = load_files([path])
    picked, matched = rank_replies(
        posts,
        topic="AI agents",
        limit=10,
        min_followers=500,
        max_age_hours=24,
        exclude=[],
        seen=set(),
        now=NOW,
        min_likes=5,
    )
    assert matched == 1
    assert [post.id for post in picked] == ["981"]
    code = main(["replies", str(path), "--topic", "AI agents"])
    assert code == 0
    out = capsys.readouterr().out
    assert "Matched: 1 of 2" in out
    assert "Bank hack" not in out
    assert "question" not in out


def test_min_likes_relaxes_when_too_few_remain(tmp_path):
    users = [
        user("u1", "nimbus_notes", 2400),
        user("u2", "kettle_and_code", 1800),
        user("u3", "pixel_orchard", 9200),
    ]
    quiet = dump_search(
        tmp_path / "quiet.json",
        [
            tweet("921", "u1", "Local-first notes on a quiet morning.", likes=1, replies=0),
            tweet("922", "u2", "Local-first notes and a quiet kettle.", likes=2, replies=0),
        ],
        users[:2],
    )
    posts, _ = load_files([quiet])
    relaxed, _ = rank_replies(
        posts,
        topic="local-first notes",
        limit=5,
        min_followers=500,
        max_age_hours=24,
        exclude=[],
        seen=set(),
        now=NOW,
        min_likes=5,
    )
    assert {post.id for post in relaxed} == {"921", "922"}

    busy = dump_search(
        tmp_path / "busy.json",
        [
            tweet("931", "u1", "Local-first notes with real traction.", likes=20, replies=4),
            tweet("932", "u2", "Local-first notes from a busy thread.", likes=18, replies=3),
            tweet("933", "u3", "Local-first notes, barely liked.", likes=1, replies=0),
        ],
        users,
    )
    posts, _ = load_files([busy])
    strict, _ = rank_replies(
        posts,
        topic="local-first notes",
        limit=2,
        min_followers=500,
        max_age_hours=24,
        exclude=[],
        seen=set(),
        now=NOW,
        min_likes=5,
    )
    assert "933" not in [post.id for post in strict]


def test_phrase_relevance_beats_single_word_and_reach_is_capped(tmp_path):
    phrase = topic_relevance("AI agents keep losing the plot overnight.", "AI agents")
    single = topic_relevance("Secret agents of chaos met in the lobby.", "AI agents")
    assert phrase > single
    assert reach_score(2_000_000) == reach_score(50_000)

    users = [
        user("u1", "nimbus_notes", 2_000),
        user("u2", "mega_follow", 2_000_000),
    ]
    path = dump_search(
        tmp_path / "phrase.json",
        [
            tweet("941", "u1", "AI agents keep losing context after two tools.", likes=30, replies=8),
            tweet("942", "u2", "The agents shipped a small patch today.", likes=30, replies=8),
        ],
        users,
    )
    posts, _ = load_files([path])
    picked, matched = rank_replies(
        posts,
        topic="AI agents",
        limit=2,
        min_followers=500,
        max_age_hours=24,
        exclude=[],
        seen=set(),
        now=NOW,
        min_likes=5,
    )
    assert matched == 1
    assert picked[0].id == "941"


def test_optional_avoid_downranks(tmp_path):
    users = [
        user("u1", "nimbus_notes", 2400),
        user("u2", "kettle_and_code", 1800),
        user("u3", "pixel_orchard", 9200),
    ]
    path = dump_search(
        tmp_path / "avoid.json",
        [
            tweet("951", "u1", "AI agents still forget the last tool call.", likes=24, replies=5),
            tweet("952", "u2", "AI agents and that pineapple rant again.", likes=40, replies=9),
            tweet("953", "u3", "AI agents need a quieter eval harness.", likes=22, replies=4),
        ],
        users,
    )
    posts, _ = load_files([path])
    picked, _ = rank_replies(
        posts,
        topic="AI agents",
        limit=2,
        min_followers=500,
        max_age_hours=24,
        exclude=[],
        seen=set(),
        now=NOW,
        min_likes=5,
        avoid=["pineapple"],
    )
    assert "952" not in [post.id for post in picked]


def test_singular_metrics_and_no_question_tag(tmp_path, frozen_now):
    users = [user("u1", "nimbus_notes", 1)]
    path = dump_search(
        tmp_path / "one.json",
        [tweet("961", "u1", "Why is this notes app export still broken?", likes=1, replies=1)],
        users,
    )
    posts, _ = load_files([path])
    lines = format_post(posts[0], now=NOW, index=1)
    assert "1 follower" in lines[0]
    assert "1 like" in lines[0]
    assert "1 reply" in lines[0]
    assert "1 likes" not in lines[0]
    assert "1 replies" not in lines[0]
    assert "question" not in lines[0]
    assert "complaint" not in lines[0]


def test_replies_cli_min_likes_flag(tmp_path, store_home, frozen_now, capsys):
    users = [user("u1", "nimbus_notes", 2400), user("u2", "kettle_and_code", 1800)]
    path = dump_search(
        tmp_path / "cli.json",
        [
            tweet("971", "u1", "Local-first notes with a real thread.", likes=12, replies=3),
            tweet("972", "u2", "Local-first notes, barely liked.", likes=1, replies=0),
        ],
        users,
    )
    code = main(["replies", str(path), "--topic", "local-first notes", "--limit", "1", "--min-likes", "5"])
    assert code == 0
    out = capsys.readouterr().out
    assert "@nimbus_notes" in out
    assert "@kettle_and_code" not in out
