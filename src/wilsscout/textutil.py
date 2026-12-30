"""Tokenising, spam checks, and small text helpers."""

from __future__ import annotations

import math
import re
from datetime import datetime, timezone

from wilsscout.parse import Post

STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "if", "then", "so", "to", "of", "in",
    "on", "for", "with", "at", "by", "from", "as", "is", "are", "was", "were",
    "be", "been", "being", "it", "its", "this", "that", "these", "those", "i",
    "you", "he", "she", "we", "they", "me", "my", "your", "our", "their", "them",
    "not", "no", "yes", "do", "does", "did", "done", "have", "has", "had",
    "will", "would", "can", "could", "should", "just", "about", "into", "over",
    "after", "before", "than", "too", "very", "also", "more", "most", "some",
    "any", "all", "out", "up", "down", "off", "again", "here", "there", "when",
    "where", "why", "how", "what", "who", "which", "whom", "whose", "because",
    "while", "until", "via", "rt", "amp", "http", "https", "www", "com", "get",
    "got", "like", "really", "still", "even", "much", "many", "one", "im",
    "dont", "cant", "ive", "id", "ill", "youre", "thats", "theres",
}

TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9+#'-]{1,}", re.I)
HASHTAG_RE = re.compile(r"#(\w+)")
URL_RE = re.compile(r"https?://\S+", re.I)

SPAM_PATTERNS = [
    re.compile(p, re.I)
    for p in (
        r"\bgiveaway\b",
        r"\brt\s+to\s+win\b",
        r"\bretweet\s+to\s+win\b",
        r"\bfollow\s+to\s+win\b",
        r"\bwinner\s+(will\s+be\s+)?announced\b",
        r"\btag\s+\d+\s+friends\b",
        r"\bfollow\s+for\s+follow\b",
        r"\bfollow\s*4\s*follow\b",
        r"\bf4f\b",
        r"\b#f4f\b",
        r"\bfollow\s*back\b",
        r"\bifb\b",
        r"\blike\s+if\s+you\b",
        r"\brt\s+if\s+you\b",
        r"\bretweet\s+if\s+you\b",
        r"\bcomment\s+(yes|below|done)\b",
        r"\bdrop\s+a\s+(like|comment|follow)\b",
        r"\bsmash\s+(that\s+)?like\b",
        r"\bdouble\s+tap\b",
        r"\bdm\s+(me|us)\s+(for|to)\b",
        r"\bclick\s+(the\s+)?link\b",
        r"\bairdrop\b",
        r"\bfree\s+(crypto|nft|money)\b",
        r"\b100x\b",
        r"\bwhats?app\s+me\b",
        r"\btelegram\.me\b",
        r"\bcash\s*app\b",
        r"\bonlyfans\b",
        r"\bcheck\s+my\s+(bio|profile)\s+for\b",
    )
]

QUESTION_HINTS = re.compile(
    r"\?|^(who|what|why|how|when|where|anyone|anybody|does|do|is|are|can|could|should)\b",
    re.I,
)
COMPLAINT_HINTS = re.compile(
    r"\b(hate|broken|bug|bugs|annoying|frustrated|terrible|awful|worst|"
    r"doesn't work|doesnt work|don't work|dont work|can't|cant|wish|"
    r"disappointed|slow|crash|crashes|issue|issues|problem|problems|"
    r"useless|nightmare|fed up|sick of|tired of)\b",
    re.I,
)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def tokenize(text: str) -> list[str]:
    cleaned = URL_RE.sub(" ", text.lower())
    tokens = []
    for match in TOKEN_RE.findall(cleaned):
        token = match.lower().strip("'-")
        if len(token) < 2 or token in STOPWORDS:
            continue
        tokens.append(token)
    return tokens


def topic_terms(topic: str) -> list[str]:
    terms = tokenize(topic)
    extra = [part.lower() for part in re.split(r"\s+", topic.strip()) if len(part) > 2]
    seen: list[str] = []
    for term in terms + extra:
        if term not in seen and term not in STOPWORDS:
            seen.append(term)
    return seen


def topic_relevance(text: str, topic: str) -> float:
    terms = topic_terms(topic)
    if not terms:
        return 0.0
    haystack = text.lower()
    post_tokens = set(tokenize(text))
    hits = 0.0
    for term in terms:
        if term in post_tokens or term in haystack:
            hits += 1.0
        elif any(term in token or token in term for token in post_tokens if len(token) > 3):
            hits += 0.4
    phrase = topic.strip().lower()
    if phrase and phrase in haystack:
        hits += 1.0
    return min(hits / max(len(terms), 1), 2.0)


def engagement_velocity(post: Post, now: datetime) -> float:
    age = post.age_hours(now)
    hours = 0.35 if age is None else max(age, 0.35)
    weighted = (
        post.likes
        + 2.0 * post.replies
        + 1.5 * post.retweets
        + 1.5 * post.quotes
        + 0.5 * post.bookmarks
    )
    return weighted / hours


def reach_score(followers: int) -> float:
    return math.log10(max(followers, 1) + 1)


def reply_score(post: Post, topic: str, now: datetime) -> float:
    relevance = topic_relevance(post.text, topic)
    velocity = math.log1p(engagement_velocity(post, now))
    reach = reach_score(post.followers)
    question_bonus = 0.25 if is_question(post.text) else 0.0
    return 3.2 * relevance + 1.6 * velocity + 1.1 * reach + question_bonus


def is_spam(text: str) -> bool:
    if not text or not text.strip():
        return True
    lowered = text.lower()
    if any(pattern.search(lowered) for pattern in SPAM_PATTERNS):
        return True
    hashtags = HASHTAG_RE.findall(text)
    if len(hashtags) >= 6:
        return True
    letters = re.sub(r"[^a-z]", "", lowered)
    if len(letters) >= 24 and len(set(letters)) <= 4:
        return True
    urls = URL_RE.findall(text)
    if len(urls) >= 3:
        return True
    return False


def contains_excluded(text: str, exclude: list[str]) -> bool:
    if not exclude:
        return False
    haystack = text.lower()
    return any(word.lower() in haystack for word in exclude if word)


def is_question(text: str) -> bool:
    return bool(QUESTION_HINTS.search(text.strip()))


def is_complaint(text: str) -> bool:
    return bool(COMPLAINT_HINTS.search(text))


def cap_text(text: str, limit: int = 400) -> str:
    compact = re.sub(r"\s+", " ", text).strip()
    if len(compact) <= limit:
        return compact
    cut = compact[: limit - 1].rstrip()
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut + "…"


def format_count(n: int) -> str:
    if n >= 1_000_000:
        value = n / 1_000_000
        return f"{value:.1f}m".replace(".0m", "m")
    if n >= 1_000:
        value = n / 1_000
        return f"{value:.1f}k".replace(".0k", "k")
    return str(n)


def format_age(hours: float | None) -> str:
    if hours is None:
        return "?"
    if hours < 1:
        minutes = max(int(hours * 60), 1)
        return f"{minutes}m"
    if hours < 48:
        return f"{int(round(hours))}h"
    days = hours / 24
    return f"{int(round(days))}d"


def parse_exclude(values: list[str] | None) -> list[str]:
    words: list[str] = []
    for value in values or []:
        for part in re.split(r"[,]+", value):
            cleaned = part.strip()
            if cleaned:
                words.append(cleaned)
    return words
