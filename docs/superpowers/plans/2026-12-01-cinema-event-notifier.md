# 극장 이벤트 디스코드 알림 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** CGV·메가박스·롯데시네마에 새로 올라온 굿즈·경품 이벤트를 30분마다 확인해 디스코드 웹훅으로 알린다.

**Architecture:** 한 번 실행하면 확인하고 끝나는 Python 스크립트다. 극장별 수집기가 목록을 공통 `Event`로 바꾸고, `main`이 기록(`state/seen.json`)과 비교해 새 이벤트만 키워드 필터를 거쳐 디스코드로 보낸다. GitHub Actions가 30분마다 실행하고 바뀐 기록을 커밋한다.

**Tech Stack:** Python 3.12, httpx, beautifulsoup4, pytest, GitHub Actions

**Spec:** `docs/superpowers/specs/2026-12-01-cinema-event-notifier-design.md`

## Global Constraints

- Python 3.12 이상. 실행 의존성은 `httpx`, `beautifulsoup4`뿐이다. 개발 의존성은 `pytest`.
- 패키지 경로는 `src/cinema_events/`, 실행 명령은 `python -m cinema_events`.
- `chain` 값은 `"cgv"`, `"megabox"`, `"lotte"` 세 가지다.
- 테스트는 네트워크를 쓰지 않는다. HTTP는 `httpx.MockTransport`로 대체한다.
- 모든 HTTP 요청에 타임아웃 20초와 브라우저 User-Agent(`Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36`)를 쓴다.
- 웹훅 URL은 환경변수 `DISCORD_WEBHOOK_URL`로만 받는다. 코드, 로그, 커밋에 남기지 않는다.
- 커밋 메시지는 Conventional Commits 형식에 한국어 설명을 쓴다. 예: `feat: CGV 이벤트 수집기 추가`.
- 작업 시작 전에 `git switch -c feat/cinema-event-notifier`로 브랜치를 만든다(현재 HEAD가 분리된 상태다).

## Review Focus

1. 사이트가 200으로 응답했지만 목록이 0건인 경우(차단 페이지, 구조 변경). 실패로 세어 연속 3회면 경고가 가야 한다. → Task 6
2. 첫 실행 때 한 극장만 실패한 경우. 그 극장은 다음 성공 때 알림 없이 기록만 해야 한다. → Task 6
3. 같은 이벤트가 한 번의 수집에서 두 번 나오는 경우(메가박스는 여러 탭에 중복 노출). 알림은 1번만 가야 한다. → Task 3, Task 6
4. 디스코드가 429를 돌려준 경우. `retry_after`만큼 기다렸다 1번 재시도하고, 그래도 실패하면 기록하지 않아 다음 실행에 다시 보낸다. → Task 5
5. `state/seen.json`이 없거나 깨진 경우. 없으면 빈 상태로 시작하고, 깨졌으면 덮어쓰지 않고 오류로 끝낸다(덮어쓰면 수백 건이 다시 초기화되거나 재전송된다). → Task 2

---

### Task 1: 프로젝트 뼈대, Event, 키워드 필터

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `config.toml`
- Create: `src/cinema_events/__init__.py`, `src/cinema_events/models.py`, `src/cinema_events/filter.py`
- Test: `tests/test_filter.py`

**Interfaces:**
- Produces:
  - `models.Event` — `@dataclass(frozen=True)`, 필드 `chain: str`, `event_id: str`, `title: str`, `start_date: str`, `end_date: str`, `image_url: str | None`, `url: str`. 날짜는 `YYYY-MM-DD` 문자열.
  - `filter.load_keywords(path: Path) -> list[str]`
  - `filter.matches(title: str, keywords: list[str]) -> bool`

- [ ] **Step 1: `pyproject.toml`, `.gitignore`, `config.toml` 작성**

`pyproject.toml`: 프로젝트명 `cinema-events`, `requires-python = ">=3.12"`, 의존성 `httpx`, `beautifulsoup4`, optional `dev = ["pytest"]`, setuptools `src` 레이아웃, `[tool.pytest.ini_options] pythonpath = ["src"]`.

`config.toml`:

```toml
# 제목에 아래 단어가 하나라도 들어간 이벤트만 알린다.
keywords = [
  "굿즈", "증정", "경품", "포스터", "뱃지", "배지", "오리지널 티켓",
  "아트카드", "필름마크", "키링", "엽서", "스티커", "드로우", "추첨",
  "현장 이벤트",
]
```

`python3.12 -m venv .venv && .venv/bin/pip install -e '.[dev]'`로 설치한다. `.gitignore`에 `.venv/`, `__pycache__/`, `*.egg-info/`, `.pytest_cache/`.

- [ ] **Step 2: 실패하는 테스트 작성**

```python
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
```

- [ ] **Step 3: 실패 확인** — `.venv/bin/pytest tests/test_filter.py -v` → import 오류로 FAIL

- [ ] **Step 4: `models.py`, `filter.py` 구현**

`matches`는 제목과 키워드 모두 `casefold()` 후 공백 문자를 전부 지우고 부분 문자열로 비교한다. `load_keywords`는 `tomllib`로 `keywords` 배열을 읽는다.

- [ ] **Step 5: 통과 확인** — `.venv/bin/pytest tests/test_filter.py -v` → 5 passed

- [ ] **Step 6: 커밋** — `chore: 프로젝트 뼈대와 키워드 필터 추가`

---

### Task 2: 기록 저장소 (`state/seen.json`)

**Files:**
- Create: `src/cinema_events/state.py`
- Test: `tests/test_state.py`

**Interfaces:**
- Produces:
  - `state.ChainState` — `@dataclass`, 필드 `seen: set[str]`(기본 빈 집합), `failures: int = 0`, `initialized: bool = False`
  - `state.load_state(path: Path) -> dict[str, ChainState]` — 항상 `"cgv"`, `"megabox"`, `"lotte"` 세 키를 가진다.
  - `state.save_state(path: Path, state: dict[str, ChainState]) -> None`
  - `state.StateError(Exception)`

파일 형식:

```json
{
  "cgv": {"initialized": true, "failures": 0, "seen": ["202611091775"]},
  "megabox": {"initialized": false, "failures": 0, "seen": []},
  "lotte": {"initialized": false, "failures": 0, "seen": []}
}
```

- [ ] **Step 1: 실패하는 테스트 작성**

```python
def test_missing_file_gives_empty_state(tmp_path):
    st = load_state(tmp_path / "nope.json")
    assert set(st) == {"cgv", "megabox", "lotte"}
    assert st["cgv"] == ChainState(seen=set(), failures=0, initialized=False)

def test_roundtrip(tmp_path):
    p = tmp_path / "state" / "seen.json"   # 상위 폴더가 없어도 저장된다
    st = load_state(p)
    st["cgv"] = ChainState(seen={"2", "1"}, failures=2, initialized=True)
    save_state(p, st)
    assert load_state(p)["cgv"] == ChainState(seen={"1", "2"}, failures=2, initialized=True)

def test_seen_saved_sorted_for_small_diffs(tmp_path):
    p = tmp_path / "seen.json"
    st = load_state(p); st["lotte"].seen = {"b", "a", "c"}
    save_state(p, st)
    assert json.loads(p.read_text())["lotte"]["seen"] == ["a", "b", "c"]

def test_corrupt_file_raises_and_is_not_overwritten(tmp_path):
    p = tmp_path / "seen.json"; p.write_text("{not json")
    with pytest.raises(StateError):
        load_state(p)
    assert p.read_text() == "{not json"

def test_file_missing_one_chain_fills_default(tmp_path):
    p = tmp_path / "seen.json"
    p.write_text('{"cgv": {"initialized": true, "failures": 0, "seen": ["1"]}}')
    assert load_state(p)["megabox"].initialized is False
```

- [ ] **Step 2: 실패 확인** — `.venv/bin/pytest tests/test_state.py -v` → FAIL
- [ ] **Step 3: `state.py` 구현** — JSON은 `ensure_ascii=False, indent=2`, 끝에 개행. 임시 파일에 쓴 뒤 `os.replace`로 바꾼다.
- [ ] **Step 4: 통과 확인** — 5 passed
- [ ] **Step 5: 커밋** — `feat: 이벤트 기록 저장소 추가`

---

### Task 3: 수집기 세 개

세 수집기는 같은 모양이라 한 태스크로 묶되, 극장마다 테스트→구현→커밋을 따로 한다.

**Files:**
- Create: `src/cinema_events/sources/__init__.py`, `sources/cgv.py`, `sources/megabox.py`, `sources/lotte.py`
- Test: `tests/test_cgv.py`, `tests/test_megabox.py`, `tests/test_lotte.py`

**Interfaces:**
- Consumes: `models.Event`
- Produces:
  - `sources.SourceError(Exception)` — 응답 모양이 예상과 다를 때.
  - 각 모듈에 `fetch(client: httpx.Client) -> list[Event]`. 진행 중인 이벤트를 전부, `event_id` 중복 없이 돌려준다. HTTP 오류는 `raise_for_status()`로 그대로 올린다.
  - `sources.ALL: dict[str, Callable[[httpx.Client], list[Event]]]` — `{"cgv": cgv.fetch, "megabox": megabox.fetch, "lotte": lotte.fetch}`

테스트는 `httpx.Client(transport=httpx.MockTransport(handler))`를 넘기고, handler가 요청을 기록하면서 아래 응답을 돌려준다.

#### CGV

- 요청: `GET https://cgv.co.kr/api/v1/content/event/evt/evt/searchEvtListForPage`
- 쿼리: `coCd=A420`, `evntCtgryLclsCd=`, `evntCtgryMclsCd=`, `evntCtgrySclsCd=`, `sscnsChoiYn=N`, `siteLst=`, `expnYn=N`, `expoChnlCd=01`, `custNo=`, `startRow=<0,100,200…>`, `listCount=100`
- 헤더: `Accept: application/json`, `Accept-Language: ko-KR`, `Referer: https://cgv.co.kr/`
- `data.totalCount`만큼 모일 때까지, 또는 빈 `list`가 나올 때까지 넘긴다. 최대 20페이지.
- 매핑: `event_id=evntNo`, `title=evntNm`(strip), 날짜는 `evntStartDt`/`evntEndDt`의 앞 10글자, `url=https://cgv.co.kr/evt/eventDetail?evntNo=<evntNo>`, `image_url=https://cdn.cgv.co.kr/<mduBanrPhyscFilePathnm>/<mduBanrPhyscFnm>`(둘 중 하나라도 없으면 `None`)
- `statusCode != 0`이거나 `data.list`가 리스트가 아니면 `SourceError`.

- [ ] **Step 1: 실패하는 테스트 작성**

```python
ITEM = {"evntNo": "202611091775", "evntNm": " 아티스트 뱃지 [이성과 감성] ",
        "evntStartDt": "2026-10-28 00:00:00", "evntEndDt": "2026-11-30 23:59:59",
        "mduBanrPhyscFilePathnm": "cgvpomscontent/ips/evnt/2026/1023",
        "mduBanrPhyscFnm": "fed4.png"}

def test_maps_fields():
    # handler: {"statusCode":0,"data":{"totalCount":1,"list":[ITEM]}}
    assert events == [Event("cgv", "202611091775", "아티스트 뱃지 [이성과 감성]",
        "2026-10-28", "2026-11-30",
        "https://cdn.cgv.co.kr/cgvpomscontent/ips/evnt/2026/1023/fed4.png",
        "https://cgv.co.kr/evt/eventDetail?evntNo=202611091775")]

def test_requests_ongoing_only():
    assert request.url.params["expnYn"] == "N" and request.url.params["coCd"] == "A420"

def test_paginates_until_total():
    # totalCount=150, 1페이지 100건, 2페이지 50건 → 요청 2번, startRow "0"과 "100", 결과 150건

def test_missing_image_gives_none():      # mduBanrPhyscFnm 이 None
def test_bad_status_raises_source_error() # {"statusCode": -1, "data": None}
def test_non_json_raises_source_error()   # 본문이 "<html>차단</html>"
```

- [ ] **Step 2: 실패 확인** — `.venv/bin/pytest tests/test_cgv.py -v` → FAIL
- [ ] **Step 3: `sources/__init__.py`(`SourceError`)와 `sources/cgv.py` 구현**
- [ ] **Step 4: 통과 확인** — 6 passed
- [ ] **Step 5: 커밋** — `feat: CGV 이벤트 수집기 추가`

#### 메가박스

- 요청: `POST https://www.megabox.co.kr/on/oh/ohe/Event/eventMngDiv.do`
- 헤더: `Content-Type: application/json; charset=UTF-8`, `Referer: https://www.megabox.co.kr/event`
- JSON 본문: `{"currentPage": "<n>", "recordCountPerPage": "100", "eventStatCd": "ONG", "eventTitle": "", "eventDivCd": "<탭>", "eventTyCd": "", "orderReqCd": "ONGlist"}` — 값은 모두 문자열.
- 탭 `CED01`, `CED02`, `CED03`, `CED04`, `CED05`를 각각 호출한다. 응답 HTML의 `input#totCount` 값만큼 모일 때까지 `currentPage`를 올린다(최대 10페이지). `totCount`가 없으면 그 탭은 0건이다.
- 파싱: `a.eventBtn`마다 `event_id=data-no`, `title=p.tit` 텍스트(strip), `image_url=p.img img[src]`(없으면 `None`), 날짜는 `p.date`의 `2026.12.05 ~ 2026.12.06`을 `~`로 나눠 `.`을 `-`로 바꾼다. `url=https://www.megabox.co.kr/event/detail?eventNo=<data-no>`.
- 탭 사이 중복은 `event_id`로 제거하고 처음 나온 것을 남긴다.

- [ ] **Step 1: 실패하는 테스트 작성**

```python
def page(items, tot):  # items: [(no, title)]
    lis = "".join(f'''<li><a href="#" data-no="{no}" class="eventBtn">
      <p class="img"><img src="https://img.megabox.co.kr/e/{no}.jpg"></p>
      <p class="tit"> {t} </p><p class="date"> 2026.12.05 ~ 2026.12.06 </p></a></li>''' for no, t in items)
    return f'<input type="hidden" id="totCount" name="totCount" value="{tot}" /><div class="event-list"><ul>{lis}</ul></div>'

def test_maps_fields():
    # CED01만 page([("21746", "메가박스 아트그라피 &lt;천년여우&gt;")], 1), 나머지 탭은 "<div></div>"
    assert events == [Event("megabox", "21746", "메가박스 아트그라피 <천년여우>",
        "2026-12-05", "2026-12-06", "https://img.megabox.co.kr/e/21746.jpg",
        "https://www.megabox.co.kr/event/detail?eventNo=21746")]

def test_calls_all_five_tabs():
    assert {json.loads(r.content)["eventDivCd"] for r in requests} == {"CED01","CED02","CED03","CED04","CED05"}

def test_dedupes_across_tabs():    # 같은 data-no 가 CED01, CED03 에 모두 있음 → 1건
def test_paginates_within_tab():   # totCount=150, 1페이지 100건, 2페이지 50건 → 150건, currentPage "1","2"
def test_tab_without_totcount_is_empty()
def test_missing_date_gives_empty_strings()  # p.date 없음 → start_date == end_date == ""
```

- [ ] **Step 2: 실패 확인** — FAIL
- [ ] **Step 3: `sources/megabox.py` 구현** — `BeautifulSoup(html, "html.parser")`
- [ ] **Step 4: 통과 확인** — 6 passed
- [ ] **Step 5: 커밋** — `feat: 메가박스 이벤트 수집기 추가`

#### 롯데시네마

- 요청: `POST https://www.lottecinema.co.kr/LCWS/Event/EventData.aspx`, 폼 인코딩, 필드 `paramList`에 JSON 문자열.
- JSON: `{"MethodName": "GetEventLists", "channelType": "HO", "osType": "W", "osVersion": "Mozilla/5.0", "EventClassificationCode": "0", "SearchText": "", "CinemaID": "", "PageNo": <n>, "PageSize": 100, "MemberNo": "0"}` — `"0"`이 전체 분류다.
- 헤더: `Referer: https://www.lottecinema.co.kr/NLCHS/Event`
- `TotalCount`만큼 모일 때까지 `PageNo`를 올린다(최대 10페이지).
- 매핑: `event_id=EventID`, `title=EventName`(strip), 날짜는 `ProgressStartDate`/`ProgressEndDate`의 `.`을 `-`로, `image_url=ImageUrl`(`http://`는 `https://`로 바꾸고, 호스트 뒤의 `//`는 `/`로 고친다), `url=https://www.lottecinema.co.kr/NLCHS/Event/EventTemplateInfo?eventId=<EventID>`
- `IsOK != "true"`이거나 `Items`가 리스트가 아니면 `SourceError`.

- [ ] **Step 1: 실패하는 테스트 작성**

```python
ITEM = {"EventID": "401010016926050", "EventName": "<슬픈 열대> 굿즈 상영회",
        "ProgressStartDate": "2026.12.12", "ProgressEndDate": "2026.12.15",
        "ImageUrl": "http://cf.lottecinema.co.kr//Media/Event/3ce0.png"}

def test_maps_fields():
    # {"IsOK":"true","TotalCount":1,"Items":[ITEM]}
    assert events == [Event("lotte", "401010016926050", "<슬픈 열대> 굿즈 상영회",
        "2026-12-12", "2026-12-15", "https://cf.lottecinema.co.kr/Media/Event/3ce0.png",
        "https://www.lottecinema.co.kr/NLCHS/Event/EventTemplateInfo?eventId=401010016926050")]

def test_sends_paramlist_form():
    p = json.loads(parse_qs(request.content.decode())["paramList"][0])
    assert p["MethodName"] == "GetEventLists" and p["EventClassificationCode"] == "0" and p["PageSize"] == 100

def test_paginates_until_total()        # TotalCount=109 → PageNo 1, 2
def test_not_ok_raises_source_error()   # {"IsOK":"false","Items":null}
def test_non_json_raises_source_error()
```

- [ ] **Step 2: 실패 확인** — FAIL
- [ ] **Step 3: `sources/lotte.py` 구현, `sources/__init__.py`에 `ALL` 추가**
- [ ] **Step 4: 통과 확인** — `.venv/bin/pytest tests/test_cgv.py tests/test_megabox.py tests/test_lotte.py -v` → 17 passed
- [ ] **Step 5: 커밋** — `feat: 롯데시네마 이벤트 수집기 추가`

---

### Task 4: 실제 사이트 확인 스크립트

수집기가 가짜 응답뿐 아니라 실제 사이트에서도 동작하는지 여기서 확인한다. Task 6보다 먼저 해서 매핑 오류를 일찍 잡는다.

**Files:**
- Create: `scripts/live_check.py`

**Interfaces:**
- Consumes: `sources.ALL`, `filter.load_keywords`, `filter.matches`

- [ ] **Step 1: `scripts/live_check.py` 작성** — 극장별로 `fetch`를 호출해 `극장명: 전체 N건, 키워드 통과 M건`과 통과한 제목 5개, 첫 이벤트의 `url`·`image_url`을 출력한다. 한 극장이 예외를 내도 나머지는 계속하고, 하나라도 실패하거나 0건이면 종료 코드 1.

- [ ] **Step 2: 실행** — `.venv/bin/python scripts/live_check.py`

기대: 세 극장 모두 0건보다 많다(2026-12-01 기준 CGV 약 230건, 메가박스 약 140건, 롯데시네마 약 110건). 종료 코드 0.

- [ ] **Step 3: 주소 확인** — 출력된 극장별 `url`과 `image_url` 하나씩을 `curl -s -o /dev/null -w '%{http_code}'`로 요청해 200인지 본다. CGV 이미지 주소 형식은 설계 단계에서 확인하지 못했다. 200이 아니면 CGV 페이지 HTML에서 실제 이미지 주소를 찾아 `cgv.py`와 `tests/test_cgv.py`의 기대값을 함께 고친다.

- [ ] **Step 4: 커밋** — `chore: 실제 사이트 확인 스크립트 추가`

---

### Task 5: 디스코드 전송

**Files:**
- Create: `src/cinema_events/discord.py`
- Test: `tests/test_discord.py`

**Interfaces:**
- Consumes: `models.Event`
- Produces:
  - `discord.build_embed(event: Event) -> dict`
  - `discord.send_events(client: httpx.Client, webhook_url: str, events: list[Event], sleep: Callable[[float], None] = time.sleep) -> list[Event]` — 전송에 성공한 이벤트만 돌려준다. 예외를 올리지 않는다.
  - `discord.send_warning(client: httpx.Client, webhook_url: str, text: str) -> bool`

규칙:
- 임베드: `title`은 `[CGV] 제목` 형식(256자 초과 시 255자 + `…`), `url=event.url`, `description="기간: <start> ~ <end>"`(날짜가 비면 `description` 생략), `color`, `image={"url": ...}`(`image_url`이 `None`이면 생략).
- 극장 표시명과 색: `cgv` → `CGV`, `0xE71A0F` / `megabox` → `메가박스`, `0x503396` / `lotte` → `롯데시네마`, `0x1A8CFF`
- 10건씩 묶어 `POST webhook_url`에 `{"embeds": [...]}`로 보낸다. 묶음 사이에 `sleep(1)`.
- 429면 응답 JSON의 `retry_after`(초, 없으면 2)만큼 `sleep` 후 1번 재시도한다. 그래도 2xx가 아니거나 네트워크 예외면 그 묶음은 실패로 치고 다음 묶음으로 넘어간다.
- 오류를 출력할 때 `webhook_url`은 찍지 않는다. 상태 코드만 찍는다.

- [ ] **Step 1: 실패하는 테스트 작성**

```python
E = Event("lotte", "1", "<슬픈 열대> 굿즈 상영회", "2026-12-12", "2026-12-15",
          "https://cf.lottecinema.co.kr/a.png", "https://www.lottecinema.co.kr/x?eventId=1")

def test_build_embed():
    assert build_embed(E) == {"title": "[롯데시네마] <슬픈 열대> 굿즈 상영회", "url": E.url,
        "description": "기간: 2026-12-12 ~ 2026-12-15", "color": 0x1A8CFF,
        "image": {"url": "https://cf.lottecinema.co.kr/a.png"}}

def test_embed_without_image_or_dates():
    e = build_embed(replace(E, image_url=None, start_date="", end_date=""))
    assert "image" not in e and "description" not in e

def test_long_title_truncated_to_256():
    assert len(build_embed(replace(E, title="가" * 400))["title"]) == 256

def test_sends_in_chunks_of_10():      # 23건 → POST 3번(10, 10, 3), 23건 반환
def test_failed_chunk_is_not_returned():  # 2번째 POST만 500 → 13건 반환(1번째 10 + 3번째 3)
def test_retries_once_on_429():        # 429 {"retry_after": 0.5} 다음 204 → sleep(0.5) 호출, 전부 반환
def test_429_twice_counts_as_failure()
def test_network_error_returns_empty_not_raises()  # handler 가 httpx.ConnectError 를 raise
def test_send_warning_posts_content(): # 본문 {"content": "text"}, 204 → True / 500 → False
def test_no_events_makes_no_request()
```

- [ ] **Step 2: 실패 확인** — FAIL
- [ ] **Step 3: `discord.py` 구현**
- [ ] **Step 4: 통과 확인** — 10 passed
- [ ] **Step 5: 커밋** — `feat: 디스코드 웹훅 전송 추가`

---

### Task 6: 전체 흐름 (`main`)

**Files:**
- Create: `src/cinema_events/main.py`, `src/cinema_events/__main__.py`
- Test: `tests/test_main.py`

**Interfaces:**
- Consumes: `sources.ALL`, `state.load_state/save_state/ChainState`, `filter.load_keywords/matches`, `discord.send_events/send_warning`
- Produces:
  - `main.run(*, state_path: Path, keywords: list[str], sources: dict[str, Callable[[], list[Event]]], send_events: Callable[[list[Event]], list[Event]], send_warning: Callable[[str], bool]) -> None` — 의존성을 주입받는 핵심 로직. 테스트는 이 함수만 호출한다.
  - `main.main() -> int` — 환경변수와 실제 클라이언트를 엮어 `run`을 호출한다.

`run`의 극장별 처리(극장 하나는 다른 극장에 영향을 주지 않는다):

```
events = fetch()           # 예외가 나거나 0건이면 "실패"
실패:
    failures += 1
    failures == 3 이면 send_warning("⚠️ <극장명> 이벤트 수집이 3회 연속 실패했습니다: <오류 요약>")
    다음 극장으로
성공:
    failures = 0
    events 를 event_id 로 중복 제거
    initialized 가 False:
        seen = 모든 ID, initialized = True, 알림 없음
    아니면:
        new = seen 에 없는 이벤트
        wanted = new 중 matches(title, keywords)
        sent = send_events(wanted)
        seen |= (new - wanted) 의 ID | sent 의 ID      # 전송 실패분은 기록하지 않는다
모든 극장이 끝나면 save_state (극장 처리 중 예외가 나도 저장한다)
```

`main()`: `DISCORD_WEBHOOK_URL`이 없으면 stderr에 안내를 찍고 2를 반환한다(기록은 건드리지 않는다). 경로는 저장소 루트 기준 `state/seen.json`, `config.toml`. `StateError`면 메시지를 찍고 1을 반환한다. 그 외에는 극장별 결과 한 줄씩(`cgv: 전체 233, 새 이벤트 2, 알림 1`)을 찍고 0을 반환한다. 극장 수집 실패는 종료 코드에 반영하지 않는다(워크플로 실패 메일이 30분마다 오는 것을 막기 위함이며, 경고는 디스코드로 간다).

- [ ] **Step 1: 실패하는 테스트 작성**

헬퍼: `ev(chain, id, title)`로 `Event` 생성, `sent`/`warned` 리스트에 호출을 기록하는 가짜 `send_events`(기본은 받은 것 전부 반환), `send_warning`. `KW = ["굿즈"]`.

```python
def test_first_run_records_without_notifying():
    # cgv 가 [굿즈A, 할인B] 반환, 기록 없음
    # → sent == [], seen == {"A","B"}, initialized True

def test_second_run_notifies_only_new_matching():
    # 기록: cgv initialized, seen {"A"} / fetch: [A, 굿즈C, 할인D]
    # → send_events 가 [C] 로 1번 호출, seen == {"A","C","D"}

def test_unsent_events_are_retried_next_run():
    # send_events 가 [] 반환 → seen 에 "C" 없음, "D" 는 있음

def test_one_chain_failing_does_not_block_others():
    # cgv fetch 가 RuntimeError, megabox 는 새 굿즈 1건 → megabox 알림 감, cgv failures == 1

def test_empty_result_counts_as_failure():
    # lotte fetch 가 [] → failures == 1, seen·initialized 그대로

def test_warns_once_on_third_consecutive_failure():
    # 기록 failures=2 → 실패 → warned 1건("CGV" 포함), failures == 3
    # 기록 failures=3 → 실패 → warned 0건, failures == 4

def test_success_resets_failures():
    # 기록 failures=5 → 성공 → failures == 0

def test_chain_that_failed_on_first_run_initializes_silently_later():
    # 1회차: cgv 성공, megabox 실패 / 2회차: megabox 가 굿즈 2건 반환
    # → 2회차에 megabox 알림 없음, megabox initialized True

def test_duplicate_ids_in_one_fetch_notify_once():
    # fetch 가 같은 id 의 굿즈 이벤트 2개 → send_events 에 1건

def test_state_saved_even_if_a_chain_raises_unexpectedly():
    # send_events 가 megabox 차례에 예외 → 예외는 삼키고 megabox failures 증가 없이
    # cgv 의 seen 은 파일에 저장되어 있다
```

- [ ] **Step 2: 실패 확인** — `.venv/bin/pytest tests/test_main.py -v` → FAIL
- [ ] **Step 3: `main.py`, `__main__.py` 구현** — `__main__.py`는 `raise SystemExit(main())`.
- [ ] **Step 4: 통과 확인** — `.venv/bin/pytest -v` → 전체 통과(47 passed)
- [ ] **Step 5: 로컬 실행 확인**

```bash
DISCORD_WEBHOOK_URL=https://example.invalid/webhook .venv/bin/python -m cinema_events
```

기대: 극장별 한 줄씩 출력, `새 이벤트 0, 알림 0`(첫 실행이라 알림 없음), `state/seen.json`이 생기고 세 극장 모두 `initialized: true`. 한 번 더 실행하면 `git diff state/seen.json`에 변화가 없다(새 이벤트가 그 사이 올라온 경우 제외).

웹훅 주소가 가짜여도 첫 실행은 전송을 하지 않으므로 성공한다.

- [ ] **Step 6: 커밋** — `state/seen.json`을 포함해 `feat: 새 이벤트 확인 흐름 추가`

---

### Task 7: GitHub Actions, README, 저장소 공개

**Files:**
- Create: `.github/workflows/check.yml`, `README.md`

- [ ] **Step 1: `.github/workflows/check.yml` 작성**

```yaml
name: check-events
on:
  schedule:
    - cron: "*/30 * * * *"
  workflow_dispatch:
permissions:
  contents: write
concurrency:
  group: check-events
  cancel-in-progress: false
jobs:
  check:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
          cache: pip
      - run: pip install .
      - run: python -m cinema_events
        env:
          DISCORD_WEBHOOK_URL: ${{ secrets.DISCORD_WEBHOOK_URL }}
      - name: 기록 커밋
        if: always()
        run: |
          git config user.name "github-actions[bot]"
          git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
          git add state/seen.json
          git diff --cached --quiet || (git commit -m "chore: 이벤트 기록 갱신" && git push)
```

- [ ] **Step 2: `README.md` 작성** — 다음 내용을 담는다.
  - 무엇을 하는 프로그램인지(2~3문장)
  - 설정 방법: 디스코드 채널 설정 → 연동 → 웹후크 만들기 → URL 복사 → GitHub 저장소 Settings → Secrets and variables → Actions → `DISCORD_WEBHOOK_URL` 등록
  - 키워드 바꾸는 방법(`config.toml`)
  - 로컬 실행 방법과 `scripts/live_check.py`
  - 알아둘 점: 첫 실행은 알림 없이 기록만 한다 / Actions 예약 실행은 몇 분씩 늦을 수 있다 / 알림이 오래 없으면 Actions 탭에서 워크플로가 꺼졌는지 확인한다 / 극장 사이트가 개편되면 수집기를 고쳐야 한다

- [ ] **Step 3: 커밋** — `ci: 30분 주기 확인 워크플로와 README 추가`

- [ ] **Step 4: 저장소 생성과 푸시** — 사용자가 공개 저장소 생성을 승인했다. 브랜치를 `main`에 합친 뒤 실행한다.

```bash
gh repo create KJM0424/movie-event --public --source=. --remote=origin --push
```

같은 이름의 저장소가 이미 있으면 만들지 말고 사용자에게 묻는다.

- [ ] **Step 5: 사용자에게 Secrets 등록 요청** — README의 설정 방법을 안내하고 `DISCORD_WEBHOOK_URL` 등록이 끝났는지 확인받는다.

- [ ] **Step 6: 해외 IP 확인** — `gh workflow run check-events` 후 `gh run watch`, `gh run view --log`로 로그를 본다.

기대: 세 극장 모두 `전체 N`이 0보다 크다. 어느 극장이 실패(403, 타임아웃, 0건)하면 고치려 하지 말고 어떤 극장이 어떤 오류로 막혔는지 사용자에게 보고한다. 설계 문서에 따라 맥 예약 실행으로 옮길지 상의한다.

- [ ] **Step 7: 알림 도착 확인** — `state/seen.json`에서 키워드에 걸리는 이벤트 ID 하나를 지우고 커밋·푸시한 뒤 워크플로를 다시 실행한다. 디스코드에 그 이벤트 1건이 오는지 사용자에게 확인받는다.
