# 극장 이벤트 디스코드 알림 설계

작성일: 2026-12-01

## 목적

CGV, 메가박스, 롯데시네마에 굿즈·경품 이벤트가 새로 올라오면 디스코드로 알림을 받는다. 굿즈는 선착순 소진이 많아서 직접 사이트를 돌아보지 않고도 빨리 알기 위함이다. 개인 사용용이다.

## 목표와 범위

- 목표: 세 극장의 새 이벤트 중 굿즈·경품 관련만 골라 디스코드 채널로 알린다.
- 하지 않는 것: 이벤트 자동 응모, 예매, 지점별 재고 확인, 여러 사용자 지원, 웹 화면.
- 피해야 할 것
  - 같은 이벤트를 두 번 알리는 것
  - 첫 실행 때 진행 중인 이벤트 수백 건을 한꺼번에 보내는 것
  - 한 극장이 실패했다고 나머지 극장 알림까지 멈추는 것
  - 수집이 계속 실패하는데 아무 말 없이 조용한 것

## 검토한 방식

| 방식 | 장점 | 단점 |
|---|---|---|
| GitHub Actions 예약 실행 (선택) | 무료, 컴퓨터를 꺼도 동작 | 실행이 몇 분씩 늦을 수 있음, 해외 IP 차단 가능성 |
| 내 맥에서 launchd 예약 실행 | 국내 IP, 주기 자유 | 맥이 켜져 있을 때만 동작 |
| 항상 켜진 서버 | 가장 안정적 | 서버가 필요 |

사용자가 GitHub Actions를 골랐다. 코드는 "한 번 실행하면 확인하고 끝나는 스크립트"로 만들어서, 차단되면 launchd로 그대로 옮길 수 있게 한다.

## 사용자가 정한 것

- 실행 위치: GitHub Actions 예약 실행
- 알림 대상: 굿즈·경품 중심
- GitHub 저장소: 공개. Actions 사용량 제한이 없으므로 30분 주기를 유지한다. 저장소는 `gh`로 `KJM0424` 계정에 만든다. 디스코드 웹훅 발급과 Secrets 등록은 사용자가 하며 방법을 README에 적는다.

## 내가 정한 것 (바꿀 수 있음)

- 언어: Python 3.12. HTTP는 `httpx`, 메가박스 HTML 파싱은 `beautifulsoup4`, 테스트는 `pytest`.
- 디스코드 전송: 봇 없이 웹훅 URL 하나. GitHub Secrets의 `DISCORD_WEBHOOK_URL`에 넣는다.
- 확인 주기: 30분.
- 필터: 제목에 키워드가 들어간 이벤트만 알린다. 키워드는 `config.toml`에서 고친다.
  - 포함 초기값: 굿즈, 증정, 경품, 포스터, 뱃지, 배지, 오리지널 티켓, 아트카드, 필름마크, 키링, 엽서, 스티커, 드로우, 추첨, 현장 이벤트
  - 제외 키워드 목록은 두지 않는다. 포함 키워드가 하나라도 있으면 알리고, 없으면 알리지 않는다. 놓치는 것보다 조금 더 받는 쪽이 낫다고 봤고, 불필요한 알림이 많으면 키워드를 줄여서 조정한다.
  - 대소문자와 공백 차이는 무시하고 비교한다.
- 본 이벤트 기록: 저장소의 `state/seen.json`에 극장별 이벤트 ID를 저장하고, 워크플로가 변경분을 커밋한다.
- 첫 실행: 알림 없이 현재 목록만 기록한다. 극장별로 기록이 비어 있을 때 적용한다.
- 실패 알림: 한 극장이 연속 3회 실패하면 디스코드로 경고를 1번 보낸다. 다시 성공하면 횟수를 초기화한다.

## 동작 흐름

1. 극장별 수집기가 진행 중인 이벤트 목록을 가져와 공통 형식으로 바꾼다.
2. `seen.json`에 없는 ID만 남긴다.
3. 키워드 필터를 적용한다.
4. 통과한 이벤트를 디스코드로 보낸다.
5. 새 ID를 전부 `seen.json`에 기록한다. 필터에서 걸러진 것도 기록한다.

전송이 실패한 이벤트는 기록하지 않아서 다음 실행 때 다시 시도한다.

공통 형식: `chain`, `event_id`, `title`, `start_date`, `end_date`, `image_url`, `url`

## 디스코드 메시지

이벤트 1건당 임베드 1개.

```
[CGV] [진격의 거인: 자유의 날개] 2주차 현장 이벤트
기간: 2026-12-02 ~ 2026-12-08
(배너 이미지)
제목을 누르면 이벤트 상세 페이지로 이동
```

극장별 색을 다르게 한다. 한 번에 10건 넘게 나오면 10건씩 나눠 보낸다.

## 극장별 수집 방법

2026-12-01에 국내 IP에서 직접 요청해 응답을 확인했다.

### CGV

- `GET https://cgv.co.kr/api/v1/content/event/evt/evt/searchEvtListForPage`
- 쿼리: `coCd=A420`, `evntCtgryLclsCd=`(전체), `evntCtgryMclsCd=`, `evntCtgrySclsCd=`, `sscnsChoiYn=N`, `siteLst=`, `expnYn=N`, `expoChnlCd=01`, `custNo=`, `startRow`, `listCount`
- `expnYn=N`이어야 진행 중인 이벤트만 나온다(확인 시 233건). `Y`는 종료된 것까지 1만 건 넘게 나온다.
- 응답: `data.list[]`의 `evntNo`, `evntNm`, `evntStartDt`, `evntEndDt`, `evntCtgryLclsCd`, `mduBanrPhyscFilePathnm` + `mduBanrPhyscFnm`
- `data.totalCount`까지 페이지를 넘기며 전부 가져온다.
- 분류 코드: 01 스페셜, 03 영화, 04 극장, 05 제휴/할인, 07 멤버십. 굿즈 증정은 03에 많지만 07(아티스트 뱃지)에도 있어서 분류로 자르지 않고 전체를 받아 키워드로 거른다.
- 인증 헤더 없이 응답했다. 브라우저 User-Agent와 `Accept: application/json`만 보냈다.

### 메가박스

- `POST https://www.megabox.co.kr/on/oh/ohe/Event/eventMngDiv.do`
- JSON 본문: `currentPage`, `recordCountPerPage`, `eventStatCd=ONG`, `eventTitle=""`, `eventDivCd`, `eventTyCd=""`, `orderReqCd=ONGlist`
- 응답은 HTML 조각이다. `a.eventBtn`의 `data-no`가 ID, `p.tit`이 제목, `p.date`가 기간, `p.img img`가 이미지다.
- `eventDivCd`를 비우면 분류별로 몇 건씩만 나온다. 분류 코드(`CED03` 메가Pick 등, 응답의 `fn_chgEventTab('...')`에서 확인)별로 호출해 전부 모은다.

### 롯데시네마

- `POST https://www.lottecinema.co.kr/LCWS/Event/EventData.aspx`
- 폼 필드 `paramList`에 JSON: `MethodName=GetEventLists`, `channelType=HO`, `osType=W`, `osVersion`, `EventClassificationCode`, `SearchText=""`, `CinemaID=""`, `PageNo`, `PageSize`, `MemberNo="0"`
- 응답: `Items[]`의 `EventID`, `EventName`, `ProgressStartDate`, `ProgressEndDate`, `ImageUrl`, `EventClassificationCode`
- `event.lottecinema.co.kr` 주소는 연결되지 않았다. `www` 주소를 쓴다.

## 구현자가 확인할 것

- 각 극장 상세 페이지 주소 형식. CGV는 `/evt/eventDetail`에 `evntNo`를 붙이는 것으로 보이나 열어서 확인하지 않았다. 메가박스, 롯데시네마도 확인이 필요하다.
- 메가박스 분류 코드 전체 목록과 페이지 넘김 방식.
- 롯데시네마 `EventClassificationCode` 값별 의미와, 전체를 받으려면 어떤 값을 써야 하는지.
- GitHub Actions(해외 IP)에서 세 사이트가 응답하는지. 로컬에서는 확인할 수 없고 워크플로를 실제로 돌려야 안다. 막히는 극장이 있으면 사용자에게 알리고 launchd 전환을 논의한다.

## 파일 구성 (제안)

```
src/cinema_events/
  models.py        공통 이벤트 형식
  sources/cgv.py, megabox.py, lotte.py
  filter.py        키워드 필터
  state.py         seen.json 읽기/쓰기
  discord.py       웹훅 전송
  main.py          전체 흐름
config.toml        키워드
state/seen.json
tests/             저장해 둔 응답으로 파싱·필터·상태 테스트
.github/workflows/check.yml
```

## 테스트

- 수집기: 실제 응답을 저장해 두고 파싱 결과를 확인한다. 네트워크는 쓰지 않는다.
- 필터, 상태, 첫 실행 처리, 전송 실패 시 미기록, 한 극장 실패 시 나머지 진행을 각각 테스트한다.
- 마지막에 로컬에서 실제 사이트를 대상으로 1회 실행해 확인한다. 디스코드 전송은 웹훅 URL을 받은 뒤 확인한다.
