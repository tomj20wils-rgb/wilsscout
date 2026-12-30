from __future__ import annotations

import json

from tests.conftest import dump_search, tweet, user
from wilsscout.parse import build_url, iter_payloads, load_files


def test_raw_decode_tolerates_leading_and_trailing_text(tmp_path):
    users = [user("u1", "nimbus_notes", 2400)]
    tweets = [tweet("101", "u1", "Local-first notes should work on a train.")]
    path = tmp_path / "search.txt"
    blob = {
        "data": tweets,
        "includes": {"users": users},
    }
    path.write_text(
        "Saved tool result\n" + json.dumps(blob) + "\nThis extra line is not JSON.\nDone.\n",
        encoding="utf-8",
    )
    posts, raw = load_files([path])
    assert len(posts) == 1
    assert posts[0].id == "101"
    assert "extra line" in raw


def test_prefers_note_tweet_text(tmp_path):
    long_text = "Long note about kettle temperature and why 93 degrees keeps winning blind tastings."
    path = dump_search(
        tmp_path / "notes.json",
        [tweet("202", "u2", "Short truncated teaser…", note=long_text)],
        [user("u2", "kettle_and_code", 1800)],
    )
    posts, _ = load_files([path])
    assert posts[0].text == long_text


def test_builds_url_when_missing(tmp_path):
    path = dump_search(
        tmp_path / "nourl.json",
        [tweet("303", "u3", "Pixel orchard jam is a debugging strategy.")],
        [user("u3", "pixel_orchard", 900)],
    )
    posts, _ = load_files([path])
    assert posts[0].url == "https://x.com/pixel_orchard/status/303"
    assert build_url("pixel_orchard", "303") == posts[0].url


def test_keeps_existing_url(tmp_path):
    path = dump_search(
        tmp_path / "withurl.json",
        [tweet("304", "u3", "Already linked.", url="https://x.com/pixel_orchard/status/304")],
        [user("u3", "pixel_orchard", 900)],
    )
    posts, _ = load_files([path])
    assert posts[0].url.endswith("/304")


def test_merge_and_dedupe_across_files(tmp_path):
    users = [user("u1", "nimbus_notes", 2400), user("u4", "moss_and_mutex", 5100)]
    first = dump_search(
        tmp_path / "a.json",
        [tweet("401", "u1", "First copy of a notes rant.")],
        users[:1],
        trailer="cursor: abc",
    )
    second = dump_search(
        tmp_path / "b.json",
        [
            tweet("401", "u1", "First copy of a notes rant, now with more detail about sync."),
            tweet("402", "u4", "Mutexes are just very small queues with opinions."),
        ],
        users,
    )
    posts, _ = load_files([first, second])
    ids = sorted(post.id for post in posts)
    assert ids == ["401", "402"]
    kept = next(post for post in posts if post.id == "401")
    assert "more detail" in kept.text
    assert kept.username == "nimbus_notes"


def test_iter_payloads_skips_plain_text():
    payloads = iter_payloads("hello\n{\"data\": []}\nbye")
    assert payloads == [{"data": []}]
