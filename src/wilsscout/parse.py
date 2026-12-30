"""Load X API v2 JSON from saved Grok Bot tool-result files."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


@dataclass
class Author:
    id: str
    username: str
    name: str
    followers: int


@dataclass
class Post:
    id: str
    author_id: str
    created_at: datetime | None
    text: str
    likes: int
    replies: int
    retweets: int
    quotes: int
    bookmarks: int
    impressions: int
    url: str
    conversation_id: str
    referenced_tweets: list[dict[str, str]]
    edit_history_tweet_ids: list[str]
    in_reply_to_user_id: str
    entities: dict[str, Any] = field(default_factory=dict)
    author: Author | None = None

    @property
    def username(self) -> str:
        if self.author and self.author.username:
            return self.author.username
        return self.author_id or "unknown"

    @property
    def followers(self) -> int:
        return self.author.followers if self.author else 0

    @property
    def is_reply(self) -> bool:
        if any(ref.get("type") == "replied_to" for ref in self.referenced_tweets):
            return True
        if self.in_reply_to_user_id:
            return True
        if self.conversation_id and self.conversation_id != self.id:
            return True
        return False

    @property
    def is_retweet(self) -> bool:
        return any(ref.get("type") == "retweeted" for ref in self.referenced_tweets)

    @property
    def replied_to_ids(self) -> list[str]:
        return [
            str(ref["id"])
            for ref in self.referenced_tweets
            if ref.get("type") == "replied_to" and ref.get("id")
        ]

    def age_hours(self, now: datetime) -> float | None:
        if self.created_at is None:
            return None
        delta = now - self.created_at
        return max(delta.total_seconds() / 3600.0, 0.0)

    def canonical_id(self) -> str:
        if self.edit_history_tweet_ids:
            return str(self.edit_history_tweet_ids[0])
        return self.id


def load_files(paths: Iterable[str | Path]) -> tuple[list[Post], str]:
    """Parse, merge and dedupe posts from one or more saved files.

    Returns (posts, raw_concatenated_text).
    """
    raw_parts: list[str] = []
    posts_by_id: dict[str, Post] = {}
    users: dict[str, Author] = {}

    for path in paths:
        file_path = Path(path)
        text = file_path.read_text(encoding="utf-8")
        raw_parts.append(text)
        for payload in iter_payloads(text):
            file_users, file_posts = extract_posts(payload)
            users.update(file_users)
            for post in file_posts:
                key = post.canonical_id()
                existing = posts_by_id.get(key)
                if existing is None or _richer(post, existing):
                    posts_by_id[key] = post

    posts = list(posts_by_id.values())
    for post in posts:
        if post.author_id and post.author_id in users:
            post.author = users[post.author_id]
        if not post.url:
            post.url = build_url(post.username, post.id)

    return posts, "\n".join(raw_parts)


def iter_payloads(text: str) -> list[Any]:
    """Extract JSON values, tolerating leading and trailing plain text."""
    decoder = json.JSONDecoder()
    payloads: list[Any] = []
    i = 0
    n = len(text)
    while i < n:
        while i < n and text[i] not in "{[":
            i += 1
        if i >= n:
            break
        try:
            obj, end = decoder.raw_decode(text, i)
        except json.JSONDecodeError:
            i += 1
            continue
        payloads.extend(_unwrap(obj))
        i = end
    return payloads


def extract_posts(payload: Any) -> tuple[dict[str, Author], list[Post]]:
    users: dict[str, Author] = {}
    posts: list[Post] = []
    if not isinstance(payload, dict):
        if isinstance(payload, list):
            for item in payload:
                more_users, more_posts = extract_posts(item)
                users.update(more_users)
                posts.extend(more_posts)
        return users, posts

    includes = payload.get("includes") or {}
    if isinstance(includes, dict):
        for raw_user in includes.get("users") or []:
            author = parse_author(raw_user)
            if author:
                users[author.id] = author
        for raw_tweet in includes.get("tweets") or []:
            post = parse_post(raw_tweet)
            if post:
                posts.append(post)

    data = payload.get("data")
    if isinstance(data, dict):
        post = parse_post(data)
        if post:
            posts.append(post)
    elif isinstance(data, list):
        for raw_tweet in data:
            post = parse_post(raw_tweet)
            if post:
                posts.append(post)
    elif _looks_like_tweet(payload):
        post = parse_post(payload)
        if post:
            posts.append(post)

    return users, posts


def parse_author(raw: Any) -> Author | None:
    if not isinstance(raw, dict) or not raw.get("id"):
        return None
    metrics = raw.get("public_metrics") or {}
    followers = _as_int(metrics.get("followers_count") if isinstance(metrics, dict) else 0)
    return Author(
        id=str(raw["id"]),
        username=str(raw.get("username") or ""),
        name=str(raw.get("name") or ""),
        followers=followers,
    )


def parse_post(raw: Any) -> Post | None:
    if not isinstance(raw, dict) or not raw.get("id"):
        return None
    note = raw.get("note_tweet") or {}
    note_text = ""
    if isinstance(note, dict):
        note_text = str(note.get("text") or "")
    text = note_text.strip() or str(raw.get("text") or "")
    metrics = raw.get("public_metrics") or {}
    if not isinstance(metrics, dict):
        metrics = {}
    referenced = raw.get("referenced_tweets") or []
    if not isinstance(referenced, list):
        referenced = []
    clean_refs: list[dict[str, str]] = []
    for ref in referenced:
        if isinstance(ref, dict) and ref.get("type"):
            clean_refs.append(
                {"type": str(ref.get("type")), "id": str(ref.get("id") or "")}
            )
    history = raw.get("edit_history_tweet_ids") or []
    if not isinstance(history, list):
        history = []
    entities = raw.get("entities") if isinstance(raw.get("entities"), dict) else {}
    return Post(
        id=str(raw["id"]),
        author_id=str(raw.get("author_id") or ""),
        created_at=parse_time(raw.get("created_at")),
        text=text,
        likes=_as_int(metrics.get("like_count")),
        replies=_as_int(metrics.get("reply_count")),
        retweets=_as_int(metrics.get("retweet_count")),
        quotes=_as_int(metrics.get("quote_count")),
        bookmarks=_as_int(metrics.get("bookmark_count")),
        impressions=_as_int(metrics.get("impression_count")),
        url=str(raw.get("url") or ""),
        conversation_id=str(raw.get("conversation_id") or raw.get("id") or ""),
        referenced_tweets=clean_refs,
        edit_history_tweet_ids=[str(x) for x in history],
        in_reply_to_user_id=str(raw.get("in_reply_to_user_id") or ""),
        entities=entities or {},
    )


def parse_time(value: Any) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def build_url(username: str, post_id: str) -> str:
    handle = username.strip().lstrip("@") or "i"
    return f"https://x.com/{handle}/status/{post_id}"


def _unwrap(obj: Any) -> list[Any]:
    if isinstance(obj, list):
        found: list[Any] = []
        for item in obj:
            found.extend(_unwrap(item))
        return found or [obj]
    if not isinstance(obj, dict):
        return []
    if "data" in obj or "includes" in obj or _looks_like_tweet(obj):
        return [obj]
    for key in ("result", "response", "body", "tweet", "tweets"):
        if key in obj:
            return _unwrap(obj[key])
    return [obj]


def _looks_like_tweet(obj: dict[str, Any]) -> bool:
    return bool(obj.get("id") and (obj.get("text") or obj.get("note_tweet") or obj.get("author_id")))


def _as_int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _richer(candidate: Post, existing: Post) -> bool:
    if candidate.id != existing.id and candidate.created_at and existing.created_at:
        return candidate.created_at >= existing.created_at
    cand_len = len(candidate.text)
    exist_len = len(existing.text)
    if cand_len != exist_len:
        return cand_len > exist_len
    return (candidate.likes + candidate.replies) >= (existing.likes + existing.replies)
