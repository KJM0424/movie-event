import json

import pytest

from cinema_events.state import ChainState, StateError, load_state, save_state


def test_missing_file_gives_empty_state(tmp_path):
    st = load_state(tmp_path / "nope.json")
    assert set(st) == {"cgv", "megabox", "lotte"}
    assert st["cgv"] == ChainState(seen=set(), failures=0, initialized=False)


def test_roundtrip(tmp_path):
    p = tmp_path / "state" / "seen.json"  # 상위 폴더가 없어도 저장된다
    st = load_state(p)
    st["cgv"] = ChainState(seen={"2", "1"}, failures=2, initialized=True)
    save_state(p, st)
    assert load_state(p)["cgv"] == ChainState(seen={"1", "2"}, failures=2, initialized=True)


def test_seen_saved_sorted_for_small_diffs(tmp_path):
    p = tmp_path / "seen.json"
    st = load_state(p)
    st["lotte"].seen = {"b", "a", "c"}
    save_state(p, st)
    assert json.loads(p.read_text())["lotte"]["seen"] == ["a", "b", "c"]


def test_corrupt_file_raises_and_is_not_overwritten(tmp_path):
    p = tmp_path / "seen.json"
    p.write_text("{not json")
    with pytest.raises(StateError):
        load_state(p)
    assert p.read_text() == "{not json"


def test_file_missing_one_chain_fills_default(tmp_path):
    p = tmp_path / "seen.json"
    p.write_text('{"cgv": {"initialized": true, "failures": 0, "seen": ["1"]}}')
    st = load_state(p)
    assert st["megabox"].initialized is False
    assert st["cgv"].seen == {"1"}
