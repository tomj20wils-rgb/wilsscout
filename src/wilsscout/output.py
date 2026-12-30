"""Compact plain-text and JSON output, plus token stats."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from wilsscout.parse import Post
from wilsscout.textutil import (
    cap_text,
    format_age,
    format_count,
    format_metric,
    is_complaint,
    is_question,
)

try:
    import tiktoken
except ImportError:  # pragma: no cover
    tiktoken = None  # type: ignore


def count_tokens(text: str) -> int:
    if not text:
        return 0
    if tiktoken is None:
        return max(1, len(text) // 4)
    encoding = tiktoken.get_encoding("o200k_base")
    return len(encoding.encode(text))


def stats_line(raw_text: str, shortlist_text: str) -> str:
    raw = count_tokens(raw_text)
    short = count_tokens(shortlist_text)
    saved = 0 if raw <= 0 else round(100 * (raw - short) / raw)
    return f"Raw: {raw} tokens | Shortlist: {short} tokens | Saved: {saved}%"


def render_posts(
    posts: list[Post],
    *,
    now: datetime,
    heading: str,
    voice: str = "",
    extra_lines: list[str] | None = None,
) -> str:
    lines: list[str] = [heading]
    if voice:
        lines.append(f"Voice: {voice}")
    if extra_lines:
        lines.extend(extra_lines)
    if not posts:
        lines.append("No matching posts.")
    for index, post in enumerate(posts, start=1):
        lines.append("")
        lines.extend(format_post(post, now=now, index=index))
    return "\n".join(lines).rstrip() + "\n"


def format_post(post: Post, *, now: datetime, index: int | None = None) -> list[str]:
    prefix = f"{index}. " if index is not None else ""
    meta = (
        f"{prefix}@{post.username} · {format_metric(post.followers, 'follower', 'followers')} · "
        f"{format_metric(post.likes, 'like', 'likes')} · {format_metric(post.replies, 'reply', 'replies')} · "
        f"{format_age(post.age_hours(now))}"
    )
    flags = []
    if is_question(post.text):
        flags.append("question")
    if is_complaint(post.text):
        flags.append("complaint")
    if flags:
        meta += " · " + ", ".join(flags)
    return [meta, cap_text(post.text), post.url]


def render_ideas(
    themes: list[tuple[str, int]],
    posts: list[Post],
    *,
    now: datetime,
    heading: str,
    voice: str = "",
) -> str:
    extra = ["Themes:"]
    if themes:
        extra.extend(f"  {term} ({count})" for term, count in themes)
    else:
        extra.append("  (none stood out)")
    extra.append("")
    extra.append("Representative posts:")
    body = render_posts(posts, now=now, heading=heading, voice=voice, extra_lines=extra)
    return body


def post_to_dict(post: Post, now: datetime) -> dict[str, Any]:
    return {
        "id": post.id,
        "author": post.username,
        "name": post.author.name if post.author else "",
        "followers": post.followers,
        "likes": post.likes,
        "replies": post.replies,
        "retweets": post.retweets,
        "quotes": post.quotes,
        "bookmarks": post.bookmarks,
        "impressions": post.impressions,
        "age_hours": None if post.age_hours(now) is None else round(post.age_hours(now) or 0, 2),
        "text": cap_text(post.text),
        "url": post.url,
        "created_at": post.created_at.isoformat() if post.created_at else None,
        "question": is_question(post.text),
        "complaint": is_complaint(post.text),
    }


def render_json(payload: dict[str, Any], raw_text: str) -> str:
    short = json.dumps(payload, ensure_ascii=False, indent=2)
    raw = count_tokens(raw_text)
    short_tokens = count_tokens(short)
    saved = 0 if raw <= 0 else round(100 * (raw - short_tokens) / raw)
    payload = dict(payload)
    payload["tokens"] = {"raw": raw, "shortlist": short_tokens, "saved_pct": saved}
    body = json.dumps(payload, ensure_ascii=False, indent=2)
    return body + "\n" + stats_line(raw_text, short) + "\n"
