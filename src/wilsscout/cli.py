"""Command-line interface for WilsScout."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from wilsscout import __version__
from wilsscout.output import (
    post_to_dict,
    render_json,
    render_posts,
    stats_line,
)
from wilsscout.parse import load_files
from wilsscout.rank import collect_ideas, filter_inbox, rank_replies
from wilsscout.store import add_seen, get_voice, seen_ids, set_voice
from wilsscout.textutil import parse_exclude, utcnow


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        parser.print_help()
        return 2
    try:
        return args.func(args)
    except FileNotFoundError as exc:
        missing = exc.filename or (exc.args[0] if exc.args else "unknown")
        print(f"File not found: {missing}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wilsscout",
        description="Shortlist X posts from saved search files. No network, no posting.",
    )
    parser.add_argument("--version", action="version", version=f"wilsscout {__version__}")
    sub = parser.add_subparsers(dest="command")

    replies = sub.add_parser("replies", help="Rank posts worth replying to")
    _add_files(replies)
    replies.add_argument("--topic", required=True, help="Topic to rank against")
    replies.add_argument("--limit", type=int, default=10)
    replies.add_argument("--min-followers", type=int, default=500)
    replies.add_argument("--max-age-hours", type=float, default=24)
    replies.add_argument("--min-likes", type=int, default=5)
    replies.add_argument("--exclude", action="append", default=[], help="Words to drop")
    replies.add_argument("--avoid", action="append", default=[], help="Phrases to down-rank")
    _add_json(replies)
    replies.set_defaults(func=cmd_replies)

    ideas = sub.add_parser("ideas", help="Surface themes and representative posts")
    _add_files(ideas)
    ideas.add_argument("--topic", required=True, help="Topic to scan")
    ideas.add_argument("--limit", type=int, default=15)
    ideas.add_argument("--exclude", action="append", default=[], help="Words to drop")
    ideas.add_argument("--avoid", action="append", default=[], help="Phrases to down-rank")
    _add_json(ideas)
    ideas.set_defaults(func=cmd_ideas)

    inbox = sub.add_parser("inbox", help="Replies to your own posts")
    _add_files(inbox)
    inbox.add_argument("--me", required=True, help="Your X handle")
    inbox.add_argument("--limit", type=int, default=10)
    _add_json(inbox)
    inbox.set_defaults(func=cmd_inbox)

    seen = sub.add_parser("seen", help="Remember handled post IDs")
    seen.add_argument("ids", nargs="+", help="Post IDs to skip next time")
    seen.set_defaults(func=cmd_seen)

    voice = sub.add_parser("voice", help="Store or show a short voice profile")
    voice.add_argument("action", choices=["set", "show"])
    voice.add_argument("text", nargs="*", help="Voice profile text for set")
    voice.set_defaults(func=cmd_voice)

    return parser


def cmd_replies(args: argparse.Namespace) -> int:
    posts, raw = _load(args.files)
    now = utcnow()
    picked, matched = rank_replies(
        posts,
        topic=args.topic,
        limit=max(args.limit, 0),
        min_followers=args.min_followers,
        max_age_hours=args.max_age_hours,
        exclude=parse_exclude(args.exclude),
        seen=seen_ids(),
        now=now,
        min_likes=args.min_likes,
        avoid=parse_exclude(args.avoid),
    )
    heading = f"WilsScout replies · {args.topic}"
    extra = [f"Matched: {matched} of {len(posts)}"]
    return _emit_posts(
        picked, raw, now, heading, args.json, extra=extra, mode="replies", topic=args.topic, matched=matched
    )


def cmd_ideas(args: argparse.Namespace) -> int:
    posts, raw = _load(args.files)
    now = utcnow()
    picked, matched = collect_ideas(
        posts,
        topic=args.topic,
        limit=max(args.limit, 0),
        seen=seen_ids(),
        now=now,
        exclude=parse_exclude(args.exclude),
        avoid=parse_exclude(args.avoid),
    )
    heading = f"WilsScout ideas · {args.topic}"
    extra = [f"Matched: {matched} of {len(posts)}"]
    return _emit_posts(
        picked,
        raw,
        now,
        heading,
        args.json,
        extra=extra,
        text_limit=280,
        mode="ideas",
        topic=args.topic,
        matched=matched,
    )


def cmd_inbox(args: argparse.Namespace) -> int:
    posts, raw = _load(args.files)
    now = utcnow()
    picked = filter_inbox(
        posts,
        me=args.me,
        seen=seen_ids(),
        limit=max(args.limit, 0),
        now=now,
    )
    heading = f"WilsScout inbox · @{args.me.lstrip('@')}"
    return _emit_posts(picked, raw, now, heading, args.json, mode="inbox", me=args.me)


def cmd_seen(args: argparse.Namespace) -> int:
    stored = add_seen(args.ids)
    print(f"Remembered {len(args.ids)} id(s). {len(stored)} seen in total.")
    return 0


def cmd_voice(args: argparse.Namespace) -> int:
    if args.action == "show":
        voice = get_voice()
        print(voice if voice else "No voice profile set.")
        return 0
    text = " ".join(args.text).strip()
    if not text:
        if sys.stdin.isatty():
            print("Provide a short voice profile, e.g. wilsscout voice set \"dry, brief, no hashtags\"", file=sys.stderr)
            return 1
        text = sys.stdin.read().strip()
    if not text:
        print("Voice profile is empty.", file=sys.stderr)
        return 1
    set_voice(text)
    print("Voice profile saved.")
    return 0


def _emit_posts(
    posts,
    raw: str,
    now: datetime,
    heading: str,
    as_json: bool,
    extra: list[str] | None = None,
    text_limit: int = 400,
    **meta,
) -> int:
    voice = get_voice()
    if as_json:
        payload = {
            **meta,
            "voice": voice,
            "posts": [post_to_dict(post, now, text_limit=text_limit) for post in posts],
        }
        sys.stdout.write(render_json(payload, raw))
        return 0
    shortlist = render_posts(
        posts, now=now, heading=heading, voice=voice, extra_lines=extra, text_limit=text_limit
    )
    sys.stdout.write(shortlist)
    sys.stdout.write("\n" + stats_line(raw, shortlist) + "\n")
    return 0


def _load(files: list[str]):
    missing = [path for path in files if not Path(path).is_file()]
    if missing:
        raise FileNotFoundError(missing[0])
    posts, raw = load_files(files)
    if not posts:
        raise ValueError("No posts found in the given files.")
    return posts, raw


def _add_files(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("files", nargs="+", help="Saved X API v2 JSON files")


def _add_json(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--json", action="store_true", help="Print JSON instead of plain text")
