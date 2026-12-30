from __future__ import annotations

from tests.conftest import dump_search, tweet, user
from wilsscout.cli import main
from wilsscout.store import load_store, seen_ids


def _one_post(tmp_path, tid="801"):
    return dump_search(
        tmp_path / f"{tid}.json",
        [tweet(tid, "u1", "Local-first notes on a delayed train.", likes=22, replies=4)],
        [user("u1", "nimbus_notes", 2400)],
    )


def test_seen_skips_next_run(tmp_path, store_home, frozen_now, capsys):
    path = _one_post(tmp_path)
    assert main(["seen", "801"]) == 0
    capsys.readouterr()
    assert "801" in seen_ids()
    code = main(["replies", str(path), "--topic", "local-first notes"])
    assert code == 0
    out = capsys.readouterr().out
    assert "No matching posts." in out
    stored = load_store()
    assert stored["seen"] == ["801"]


def test_voice_set_show_and_included_once(tmp_path, store_home, frozen_now, capsys):
    path = _one_post(tmp_path, "802")
    assert main(["voice", "set", "dry,", "brief,", "no", "hashtags"]) == 0
    capsys.readouterr()
    assert main(["voice", "show"]) == 0
    shown = capsys.readouterr().out
    assert "dry, brief, no hashtags" in shown
    code = main(["replies", str(path), "--topic", "local-first notes"])
    assert code == 0
    out = capsys.readouterr().out
    assert out.count("Voice: dry, brief, no hashtags") == 1


def test_cli_help_and_missing_file(store_home, capsys):
    assert main([]) == 2
    capsys.readouterr()
    assert main(["replies", "missing.json", "--topic", "x"]) == 1
    err = capsys.readouterr().err
    assert "not found" in err.lower()
