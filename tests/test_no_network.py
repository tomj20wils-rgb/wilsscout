from pathlib import Path

FORBIDDEN = (
    "urllib",
    "requests",
    "http.client",
    "http.server",
    "socket",
    "aiohttp",
    "httpx",
)


def test_package_makes_no_network_calls():
    root = Path(__file__).resolve().parents[1] / "src" / "wilsscout"
    for path in root.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        for name in FORBIDDEN:
            assert f"import {name}" not in text
            assert f"from {name}" not in text
