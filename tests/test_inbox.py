from __future__ import annotations

from tests.conftest import NOW, dump_search, tweet, user
from wilsscout.cli import main
from wilsscout.parse import load_files
from wilsscout.rank import filter_inbox


def _inbox_file(tmp_path):
    users = [
        user("me", "orchard_demo", 1500, name="Orchard Demo"),
        user("u2", "kettle_and_code", 1800),
        user("u3", "pixel_orchard", 9200),
        user("u6", "giveaway_gary", 8000),
        user("u7", "followtrain", 12000),
    ]
    tweets = [
        tweet("701", "me", "What should a tiny notes CLI do first?", hours_ago=5, likes=12, replies=4),
        tweet(
            "702",
            "u2",
            "@orchard_demo Keep it local and boring. Boring is a feature.",
            hours_ago=2,
            likes=6,
            replies=1,
            conversation_id="701",
            referenced=[{"type": "replied_to", "id": "701"}],
            in_reply_to_user_id="me",
        ),
        tweet(
            "703",
            "u3",
            "@orchard_demo Please add export before you add a mascot.",
            hours_ago=1,
            likes=9,
            replies=0,
            conversation_id="701",
            referenced=[{"type": "replied_to", "id": "701"}],
            in_reply_to_user_id="me",
        ),
        tweet(
            "704",
            "me",
            "Thanks both, export is on the list.",
            hours_ago=0.5,
            conversation_id="701",
            referenced=[{"type": "replied_to", "id": "703"}],
            in_reply_to_user_id="u3",
        ),
        tweet(
            "705",
            "u6",
            "@orchard_demo GIVEAWAY follow me and RT to win!!!",
            hours_ago=1,
            conversation_id="701",
            referenced=[{"type": "replied_to", "id": "701"}],
            in_reply_to_user_id="me",
        ),
        tweet(
            "706",
            "u7",
            "Unrelated follow for follow blast.",
            hours_ago=1,
        ),
    ]
    return dump_search(tmp_path / "inbox.json", tweets, users, trailer="EOF marker")


def test_inbox_keeps_replies_drops_own_and_spam(tmp_path, store_home, frozen_now):
    path = _inbox_file(tmp_path)
    posts, _ = load_files([path])
    picked = filter_inbox(posts, me="@orchard_demo", seen=set(), limit=10, now=NOW)
    ids = [post.id for post in picked]
    assert ids == ["703", "702"] or set(ids) == {"702", "703"}
    assert "701" not in ids
    assert "704" not in ids
    assert "705" not in ids
    assert "706" not in ids


def test_inbox_cli(tmp_path, store_home, frozen_now, capsys):
    path = _inbox_file(tmp_path)
    code = main(["inbox", str(path), "--me", "orchard_demo"])
    assert code == 0
    out = capsys.readouterr().out
    assert "WilsScout inbox" in out
    assert "@kettle_and_code" in out
    assert "@pixel_orchard" in out
    assert "Thanks both" not in out
    assert "GIVEAWAY" not in out
    assert "Raw:" in out
