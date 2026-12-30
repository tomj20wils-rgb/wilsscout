from __future__ import annotations

from tests.conftest import NOW, dump_search, tweet, user
from wilsscout.cli import main
from wilsscout.output import format_post
from wilsscout.parse import load_files
from wilsscout.rank import collect_ideas, extract_themes, rank_replies
from wilsscout.textutil import is_question, is_spam, reach_score, topic_relevance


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
    picked = rank_replies(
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
    _, ideas = collect_ideas(posts, topic="local-first notes", limit=5, seen=set(), now=NOW)
    assert "903" not in [post.id for post in ideas]


def test_themes_normalise_merge_and_need_two_authors(tmp_path):
    users = [
        user("u1", "nimbus_notes", 2400),
        user("u2", "kettle_and_code", 1800),
        user("u3", "pixel_orchard", 9200),
    ]
    posts_raw = [
        tweet("911", "u1", "Open-source agents keep losing context. People are building things."),
        tweet("912", "u2", "Open source agents need better memory. Agents agents agents."),
        tweet("913", "u3", "Solo rant about pineapple pizza and AI agents."),
    ]
    path = dump_search(tmp_path / "themes.json", posts_raw, users)
    posts, _ = load_files([path])
    themes = extract_themes(posts, "AI agents")
    terms = [term for term, _ in themes]
    counts = dict(themes)
    assert "ai" not in terms
    assert "agent" not in terms
    assert "ai agent" not in terms
    assert "building" not in terms
    assert "people" not in terms
    assert "things" not in terms
    assert "open" not in terms
    assert "source" not in terms
    assert "open source" in terms
    assert counts["open source"] == 2
    assert "pineapple" not in terms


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
    relaxed = rank_replies(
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
    strict = rank_replies(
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
            tweet("942", "u2", "Secret agents of chaos met in the lobby.", likes=30, replies=8),
        ],
        users,
    )
    posts, _ = load_files([path])
    picked = rank_replies(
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
    assert picked[0].id == "941"


def test_avoid_downranks_unless_topic_matches(tmp_path):
    users = [
        user("u1", "nimbus_notes", 2400),
        user("u2", "kettle_and_code", 1800),
        user("u3", "pixel_orchard", 9200),
    ]
    path = dump_search(
        tmp_path / "avoid.json",
        [
            tweet("951", "u1", "AI agents still forget the last tool call.", likes=24, replies=5),
            tweet("952", "u2", "AI agents and that stolen election rant again.", likes=40, replies=9),
            tweet("953", "u3", "AI agents need a quieter eval harness.", likes=22, replies=4),
        ],
        users,
    )
    posts, _ = load_files([path])
    picked = rank_replies(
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
    assert "952" not in [post.id for post in picked]

    topical = rank_replies(
        posts,
        topic="stolen election",
        limit=3,
        min_followers=500,
        max_age_hours=24,
        exclude=[],
        seen=set(),
        now=NOW,
        min_likes=5,
    )
    assert any(post.id == "952" for post in topical)


def test_question_tag_and_singular_metrics(tmp_path, frozen_now):
    assert is_question("Why do notes apps hide export?")
    assert is_question("Anyone else stuck on local-first sync")
    assert not is_question("How I shipped a notes app in a weekend")
    assert not is_question("What a mess this notes app is")

    users = [user("u1", "nimbus_notes", 1)]
    path = dump_search(
        tmp_path / "one.json",
        [tweet("961", "u1", "A quiet local-first notes thought.", likes=1, replies=1)],
        users,
    )
    posts, _ = load_files([path])
    lines = format_post(posts[0], now=NOW, index=1)
    assert "1 follower" in lines[0]
    assert "1 like" in lines[0]
    assert "1 reply" in lines[0]
    assert "1 likes" not in lines[0]
    assert "1 replies" not in lines[0]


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
