from __future__ import annotations

from tests.conftest import NOW, dump_search, tweet, user
from wilsscout.cli import main
from wilsscout.parse import load_files
from wilsscout.rank import rank_replies


def _corpus(tmp_path):
    users = [
        user("u1", "nimbus_notes", 2400),
        user("u2", "kettle_and_code", 1800),
        user("u3", "pixel_orchard", 9200),
        user("u4", "moss_and_mutex", 5100),
        user("u5", "lantern_lab", 3300),
        user("u6", "giveaway_gary", 8000),
        user("u7", "followtrain", 12000),
        user("u8", "quiet_lurker", 40),
        user("u9", "old_thread", 4000),
        user("u10", "bait_and_switch", 7000),
        user("u11", "nimbus_notes_alt", 2400),
    ]
    # nimbus_notes_alt is a different id so one-per-author is tested with two posts from u1.
    tweets = [
        tweet(
            "501",
            "u1",
            "Anyone else find local-first notes apps crawl when the train wifi dies?",
            hours_ago=3,
            likes=42,
            replies=11,
        ),
        tweet(
            "502",
            "u1",
            "Another local-first notes thought from the same author.",
            hours_ago=1,
            likes=3,
            replies=0,
        ),
        tweet(
            "503",
            "u2",
            "Local-first notes plus a decent kettle is my entire personality.",
            hours_ago=4,
            likes=18,
            replies=4,
        ),
        tweet(
            "504",
            "u3",
            "Why do notes apps hide export behind three menus?",
            hours_ago=2,
            likes=60,
            replies=9,
        ),
        tweet(
            "505",
            "u6",
            "GIVEAWAY: follow and RT to win a lifetime of local-first notes stickers!",
            hours_ago=1,
            likes=200,
            replies=80,
        ),
        tweet(
            "506",
            "u7",
            "Follow for follow if you like local-first notes. F4F always.",
            hours_ago=1,
            likes=90,
            replies=40,
        ),
        tweet(
            "507",
            "u8",
            "Local-first notes changed how I draft, quietly.",
            hours_ago=2,
            likes=5,
            replies=1,
        ),
        tweet(
            "508",
            "u9",
            "Local-first notes were great last week too.",
            hours_ago=40,
            likes=70,
            replies=12,
        ),
        tweet(
            "509",
            "u10",
            "Like if you agree local-first notes are the future. Comment YES.",
            hours_ago=1,
            likes=150,
            replies=70,
        ),
        tweet(
            "510",
            "u4",
            "Unrelated mutex joke that should rank lower for this topic.",
            hours_ago=2,
            likes=25,
            replies=3,
        ),
        tweet(
            "511",
            "u5",
            "Local-first notes with crypto airdrop in the replies, classic.",
            hours_ago=2,
            likes=12,
            replies=2,
        ),
    ]
    path = dump_search(tmp_path / "replies.json", tweets, users, trailer="saved to disk")
    return path


def test_replies_rank_filters_and_one_per_author(tmp_path, store_home, frozen_now):
    path = _corpus(tmp_path)
    posts, _ = load_files([path])
    picked, matched = rank_replies(
        posts,
        topic="local-first notes",
        limit=5,
        min_followers=500,
        max_age_hours=24,
        exclude=[],
        seen=set(),
        now=NOW,
    )
    ids = [post.id for post in picked]
    authors = [post.author_id for post in picked]
    assert matched >= 4
    assert "504" not in ids  # notes apps, but not the topic phrase or all words
    assert "505" not in ids  # giveaway
    assert "506" not in ids  # follow-for-follow
    assert "507" not in ids  # min followers
    assert "508" not in ids  # too old
    assert "509" not in ids  # engagement bait
    assert "510" not in ids  # off-topic mutex joke
    assert "511" not in ids  # airdrop spam
    assert len(authors) == len(set(authors))
    assert ids.count("501") + ids.count("502") == 1
    assert picked[0].id in {"501", "503"}


def test_replies_cli_exclude_and_token_line(tmp_path, store_home, frozen_now, capsys):
    path = _corpus(tmp_path)
    code = main(
        [
            "replies",
            str(path),
            "--topic",
            "local-first notes",
            "--exclude",
            "mutex",
            "--limit",
            "3",
        ]
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "WilsScout replies" in out
    assert "mutex joke" not in out
    assert "Raw:" in out and "Shortlist:" in out and "Saved:" in out
    assert "https://x.com/" in out
    assert "@giveaway_gary" not in out


def test_replies_json(tmp_path, store_home, frozen_now, capsys):
    path = _corpus(tmp_path)
    code = main(["replies", str(path), "--topic", "local-first notes", "--json"])
    assert code == 0
    out = capsys.readouterr().out
    assert '"mode": "replies"' in out
    assert "Raw:" in out
