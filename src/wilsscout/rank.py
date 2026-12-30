"""Filter and rank posts for replies, ideas, and inbox."""

from __future__ import annotations

from collections import Counter
from datetime import datetime

from wilsscout.parse import Post
from wilsscout.textutil import (
    contains_excluded,
    engagement_velocity,
    is_complaint,
    is_question,
    is_spam,
    reply_score,
    tokenize,
    topic_relevance,
    topic_terms,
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
) -> list[Post]:
    scored: list[tuple[float, Post]] = []
    for post in posts:
        if skip_common(post, seen):
            continue
        if post.followers < min_followers:
            continue
        age = post.age_hours(now)
        if age is not None and age > max_age_hours:
            continue
        if contains_excluded(post.text, exclude):
            continue
        scored.append((reply_score(post, topic, now), post))

    scored.sort(key=lambda item: item[0], reverse=True)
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


def collect_ideas(
    posts: list[Post],
    *,
    topic: str,
    limit: int,
    seen: set[str],
    now: datetime,
) -> tuple[list[tuple[str, int]], list[Post]]:
    usable: list[Post] = []
    for post in posts:
        if skip_common(post, seen):
            continue
        usable.append(post)

    counts: Counter[str] = Counter()
    topic_skip = set(topic_terms(topic))
    for post in usable:
        weight = 1
        if is_question(post.text):
            weight += 2
        if is_complaint(post.text):
            weight += 2
        tokens = tokenize(post.text)
        for token in tokens:
            if token in topic_skip:
                continue
            counts[token] += weight
        for left, right in zip(tokens, tokens[1:]):
            if left in topic_skip and right in topic_skip:
                continue
            counts[f"{left} {right}"] += weight
        for tag in _hashtags(post):
            if tag not in topic_skip:
                counts[f"#{tag}"] += weight

    themes = [(term, count) for term, count in counts.most_common(40) if count >= 2][:12]

    def idea_key(post: Post) -> tuple:
        relevance = topic_relevance(post.text, topic) if topic else 0.0
        favour = (2 if is_question(post.text) else 0) + (2 if is_complaint(post.text) else 0)
        recency = -(post.age_hours(now) or 999)
        heat = engagement_velocity(post, now)
        return (favour, relevance, heat, recency)

    ranked = sorted(usable, key=idea_key, reverse=True)
    representatives: list[Post] = []
    authors: set[str] = set()
    for post in ranked:
        author_key = post.author_id or post.username.lower()
        if author_key in authors and len(representatives) >= max(3, limit // 2):
            continue
        authors.add(author_key)
        representatives.append(post)
        if len(representatives) >= limit:
            break
    return themes, representatives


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


def _hashtags(post: Post) -> list[str]:
    tags: list[str] = []
    entities = post.entities or {}
    for item in entities.get("hashtags") or []:
        if isinstance(item, dict) and item.get("tag"):
            tags.append(str(item["tag"]).lower())
    return tags
