"""Filter and rank posts for replies, ideas, and inbox."""

from __future__ import annotations

from collections import Counter
from datetime import datetime

from wilsscout.parse import Post
from wilsscout.textutil import (
    FILLER_THEMES,
    avoid_penalty,
    contains_excluded,
    engagement_velocity,
    is_complaint,
    is_question,
    is_spam,
    reply_score,
    stem_plural,
    theme_tokens,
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
    min_likes: int = 5,
    avoid: list[str] | None = None,
) -> list[Post]:
    eligible: list[Post] = []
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
        eligible.append(post)

    liked = [post for post in eligible if post.likes >= min_likes]
    pool = eligible if min_likes <= 0 or len(liked) < max(limit, 1) else liked

    scored = [(reply_score(post, topic, now, avoid), post) for post in pool]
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
    avoid: list[str] | None = None,
) -> tuple[list[tuple[str, int]], list[Post]]:
    usable: list[Post] = []
    for post in posts:
        if skip_common(post, seen):
            continue
        usable.append(post)

    themes = extract_themes(usable, topic)

    def idea_key(post: Post) -> tuple:
        relevance = topic_relevance(post.text, topic) if topic else 0.0
        favour = (2 if is_question(post.text) else 0) + (2 if is_complaint(post.text) else 0)
        recency = -(post.age_hours(now) or 999)
        heat = engagement_velocity(post, now)
        penalty = avoid_penalty(post.text, topic, avoid)
        return (favour, relevance - penalty, heat, recency)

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
            tags.append(stem_plural(str(item["tag"]).lower().replace("-", "")))
    return tags


def extract_themes(posts: list[Post], topic: str) -> list[tuple[str, int]]:
    topic_skip = _topic_skip(topic)
    post_counts: Counter[str] = Counter()
    authors: dict[str, set[str]] = {}

    for post in posts:
        seen_in_post: set[str] = set()
        tokens = [token for token in theme_tokens(post.text) if token not in topic_skip]
        for token in tokens:
            seen_in_post.add(token)
        for left, right in zip(tokens, tokens[1:]):
            seen_in_post.add(f"{left} {right}")
        for tag in _hashtags(post):
            if tag and tag not in topic_skip and tag not in FILLER_THEMES:
                seen_in_post.add(f"#{tag}")
        author_key = post.author_id or post.username.lower()
        for term in seen_in_post:
            if _is_topic_fragment(term, topic_skip):
                continue
            post_counts[term] += 1
            authors.setdefault(term, set()).add(author_key)

    merged = _merge_overlapping(post_counts, authors)
    ranked = [
        (term, count)
        for term, count in merged.most_common()
        if count >= 2 and len(authors.get(term, set())) >= 2
    ]
    return ranked[:12]


def _topic_skip(topic: str) -> set[str]:
    terms = {stem_plural(term) for term in topic_terms(topic)}
    phrase = " ".join(theme_tokens(topic))
    if phrase:
        terms.add(phrase)
    return {term for term in terms if term}


def _is_topic_fragment(term: str, topic_skip: set[str]) -> bool:
    cleaned = term.lstrip("#")
    if cleaned in topic_skip:
        return True
    parts = cleaned.split()
    return bool(parts) and all(part in topic_skip for part in parts)


def _merge_overlapping(
    counts: Counter[str], authors: dict[str, set[str]]
) -> Counter[str]:
    merged = Counter(counts)
    bigrams = [term for term in counts if " " in term and not term.startswith("#")]
    for bigram in bigrams:
        left, right = bigram.split(" ", 1)
        bigram_authors = authors.get(bigram, set())
        if len(bigram_authors) < 2:
            continue
        for unigram in (left, right):
            if unigram not in merged:
                continue
            uni_authors = authors.get(unigram, set())
            if uni_authors <= bigram_authors or counts[unigram] <= counts[bigram] + 1:
                merged.pop(unigram, None)
                authors.pop(unigram, None)
    return merged


