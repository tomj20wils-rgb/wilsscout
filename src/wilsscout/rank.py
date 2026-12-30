"""Filter and rank posts for replies, ideas, and inbox."""

from __future__ import annotations

from datetime import datetime

from wilsscout.parse import Post
from wilsscout.textutil import (
    avoid_penalty,
    contains_excluded,
    engagement_velocity,
    is_spam,
    matches_topic,
    reply_score,
    topic_relevance,
)


def skip_common(post: Post, seen: set[str]) -> bool:
    if post.id in seen or post.canonical_id() in seen:
        return True
    if post.is_retweet:
        return True
    if is_spam(post.text):
        return True
    return False


def rank_replies(
    posts: list[Post],
    *,
    topic: str,
    limit: int,
    min_followers: int,
    max_age_hours: float,
    exclude: list[str],
    seen: set[str],
    now: datetime,
    min_likes: int = 5,
    avoid: list[str] | None = None,
) -> tuple[list[Post], int]:
    matched = [post for post in posts if matches_topic(post.text, topic)]
    eligible: list[Post] = []
    for post in matched:
        if skip_common(post, seen):
            continue
        if post.followers < min_followers:
            continue
        age = post.age_hours(now)
        if age is not None and age > max_age_hours:
            continue
        if contains_excluded(post.text, exclude):
            continue
        eligible.append(post)

    liked = [post for post in eligible if post.likes >= min_likes]
    pool = eligible if min_likes <= 0 or len(liked) < max(limit, 1) else liked

    scored = [(reply_score(post, topic, now, avoid), post) for post in pool]
    scored.sort(key=lambda item: item[0], reverse=True)
    return _one_per_author(scored, limit), len(matched)


def collect_ideas(
    posts: list[Post],
    *,
    topic: str,
    limit: int,
    seen: set[str],
    now: datetime,
    exclude: list[str] | None = None,
    avoid: list[str] | None = None,
) -> tuple[list[Post], int]:
    matched = [post for post in posts if matches_topic(post.text, topic)]
    usable: list[Post] = []
    for post in matched:
        if skip_common(post, seen):
            continue
        if contains_excluded(post.text, exclude or []):
            continue
        usable.append(post)

    def idea_score(post: Post) -> float:
        relevance = topic_relevance(post.text, topic)
        heat = engagement_velocity(post, now)
        penalty = avoid_penalty(post.text, avoid)
        return 2.4 * relevance + heat - penalty

    scored = [(idea_score(post), post) for post in usable]
    scored.sort(key=lambda item: item[0], reverse=True)
    return _one_per_author(scored, limit), len(matched)


def filter_inbox(
    posts: list[Post],
    *,
    me: str,
    seen: set[str],
    limit: int,
    now: datetime,
) -> list[Post]:
    handle = me.strip().lstrip("@").lower()
    my_ids = {
        post.author_id
        for post in posts
        if post.author and post.author.username.lower() == handle
    }
    my_ids.update(
        post.author_id
        for post in posts
        if post.username.lower() == handle and post.author_id
    )
    my_post_ids = {post.id for post in posts if post.author_id in my_ids or post.username.lower() == handle}
    my_conversations = {
        post.conversation_id
        for post in posts
        if post.id in my_post_ids or post.author_id in my_ids
    }

    replies: list[Post] = []
    for post in posts:
        if skip_common(post, seen):
            continue
        if post.username.lower() == handle or post.author_id in my_ids:
            continue
        if not _is_reply_to_me(post, handle, my_ids, my_post_ids, my_conversations):
            continue
        replies.append(post)

    replies.sort(
        key=lambda post: (
            post.created_at.timestamp() if post.created_at else 0.0,
            post.replies + post.likes,
        ),
        reverse=True,
    )
    return replies[:limit]


def _one_per_author(scored: list[tuple[float, Post]], limit: int) -> list[Post]:
    picked: list[Post] = []
    authors: set[str] = set()
    for _, post in scored:
        author_key = post.author_id or post.username.lower()
        if author_key in authors:
            continue
        authors.add(author_key)
        picked.append(post)
        if len(picked) >= limit:
            break
    return picked


def _is_reply_to_me(
    post: Post,
    handle: str,
    my_ids: set[str],
    my_post_ids: set[str],
    my_conversations: set[str],
) -> bool:
    if post.in_reply_to_user_id and post.in_reply_to_user_id in my_ids:
        return True
    if any(ref_id in my_post_ids for ref_id in post.replied_to_ids):
        return True
    if post.conversation_id and post.conversation_id in my_conversations and post.is_reply:
        return True
    mention = f"@{handle}"
    if post.is_reply and mention in post.text.lower():
        return True
    # Saved searches aimed at the user's inbox are often already "to:handle".
    # If we cannot see the user's own posts, keep inbound replies.
    if post.is_reply and not my_ids and not my_post_ids:
        return True
    return False
