"""Local seen-post IDs and voice profile in ~/.wilsscout."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


def store_path() -> Path:
    override = os.environ.get("WILSSCOUT_HOME")
    if override:
        return Path(override)
    return Path.home() / ".wilsscout"


def load_store() -> dict[str, Any]:
    path = store_path()
    if not path.exists():
        return {"seen": [], "voice": ""}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"seen": [], "voice": ""}
    if not isinstance(data, dict):
        return {"seen": [], "voice": ""}
    seen = data.get("seen") or []
    if not isinstance(seen, list):
        seen = []
    voice = data.get("voice") or ""
    return {"seen": [str(x) for x in seen], "voice": str(voice)}


def save_store(data: dict[str, Any]) -> None:
    path = store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "seen": list(dict.fromkeys(str(x) for x in data.get("seen") or [])),
        "voice": str(data.get("voice") or ""),
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def seen_ids() -> set[str]:
    return set(load_store()["seen"])


def add_seen(ids: list[str]) -> list[str]:
    data = load_store()
    before = set(data["seen"])
    for post_id in ids:
        cleaned = str(post_id).strip()
        if cleaned and cleaned not in before:
            data["seen"].append(cleaned)
            before.add(cleaned)
    save_store(data)
    return data["seen"]


def get_voice() -> str:
    return load_store()["voice"].strip()


def set_voice(text: str) -> str:
    data = load_store()
    data["voice"] = text.strip()
    save_store(data)
    return data["voice"]
