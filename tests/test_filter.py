from pathlib import Path

from cinema_events.filter import load_keywords, matches

KW = ["굿즈", "오리지널 티켓", "현장 이벤트", "TTT"]


def test_matches_keyword_in_title():
    assert matches("<시그니처 포스터북 VOL.1> 굿즈 런칭", KW)


def test_no_keyword_no_match():
    assert not matches("[비씨카드] 비씨페이북 CGV콤보 5천원 할인 프로모션", KW)


def test_ignores_whitespace_and_case():
    assert matches("[듄] 오리지널티켓 No.120", KW)
    assert matches("[진격의 거인] 2주차 현장  이벤트", KW)
    assert matches("ttt 증정", KW)


def test_empty_keywords_match_nothing():
    assert not matches("굿즈", [])


def test_load_keywords_reads_repo_config():
    kws = load_keywords(Path("config.toml"))
    assert "굿즈" in kws and "경품" in kws
