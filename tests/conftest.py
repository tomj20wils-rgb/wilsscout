from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest


NOW = datetime(2026, 12, 30, 16, 0, tzinfo=timezone.utc)


def iso(hours_ago: float) -> str:
    stamp = NOW - timedelta(hours=hours_ago)
    return stamp.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def user(uid: str, username: str, followers: int, name: str | None = None) -> dict:
    return {
        "id": uid,
        "username": username,
        "name": name or username.replace("_", " ").title(),
        "public_metrics": {"followers_count": followers},
    }


def tweet(
    tid: str,
    author_id: str,
    text: str,
    *,
    hours_ago: float = 2,
    likes: int = 10,
    replies: int = 2,
    retweets: int = 1,
    quotes: int = 0,
    bookmarks: int = 0,
    impressions: int = 400,
    note: str | None = None,
    url: str | None = None,
    conversation_id: str | None = None,
    referenced: list[dict] | None = None,
    in_reply_to_user_id: str | None = None,
    hashtags: list[str] | None = None,
) -> dict:
    payload = {
        "id": tid,
        "author_id": author_id,
        "created_at": iso(hours_ago),
        "text": text,
        "public_metrics": {
            "like_count": likes,
            "reply_count": replies,
            "retweet_count": retweets,
            "quote_count": quotes,
            "bookmark_count": bookmarks,
            "impression_count": impressions,
        },
        "edit_history_tweet_ids": [tid],
        "conversation_id": conversation_id or tid,
        "entities": {},
    }
    if note:
        payload["note_tweet"] = {"text": note}
        payload["text"] = text[:40]
    if url:
        payload["url"] = url
    if referenced:
        payload["referenced_tweets"] = referenced
    if in_reply_to_user_id:
        payload["in_reply_to_user_id"] = in_reply_to_user_id
    if hashtags:
        payload["entities"]["hashtags"] = [{"tag": tag} for tag in hashtags]
    return payload


def dump_search(path: Path, tweets: list[dict], users: list[dict], trailer: str = "") -> Path:
    body = {"data": tweets, "includes": {"users": users}, "meta": {"result_count": len(tweets)}}
    text = json.dumps(body, indent=2)
    if trailer:
        text += "\n" + trailer
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def store_home(tmp_path, monkeypatch):
    home = tmp_path / "wilsscout-home"
    monkeypatch.setenv("WILSSCOUT_HOME", str(home))
    return home


@pytest.fixture
def frozen_now(monkeypatch):
    monkeypatch.setattr("wilsscout.textutil.utcnow", lambda: NOW)
    monkeypatch.setattr("wilsscout.cli.utcnow", lambda: NOW)
    return NOW
