# 극장 굿즈 이벤트 알림

메가박스, 롯데시네마의 이벤트 목록을 30분마다 확인해서, 새로 올라온 굿즈·경품 이벤트를 디스코드로 알려줍니다. GitHub Actions에서 돌아가므로 컴퓨터를 켜 두지 않아도 됩니다.

CGV는 GitHub Actions 서버(해외 IP)에서 접속이 막혀(403) 빼 두었습니다. 수집기 코드(`src/cinema_events/sources/cgv.py`)는 남아 있어서, 국내 IP에서 돌릴 때는 `src/cinema_events/sources/__init__.py`의 `ALL`에 다시 넣으면 됩니다.

## 설정

1. 디스코드에서 알림 받을 채널의 설정 → 연동 → 웹후크 → 새 웹후크를 만들고 **웹후크 URL 복사**를 누릅니다.
2. 이 저장소의 Settings → Secrets and variables → Actions → New repository secret에서 이름은 `DISCORD_WEBHOOK_URL`, 값은 복사한 URL로 등록합니다.
3. Actions 탭에서 `check-events` 워크플로를 열고 **Run workflow**로 한 번 실행해 봅니다.

웹후크 URL을 아는 사람은 누구나 그 채널에 글을 올릴 수 있습니다. 코드나 이슈에 붙여 넣지 말고 Secrets에만 넣으세요.

## 알림 기준 바꾸기

`config.toml`의 `keywords`를 고칩니다. 제목에 단어가 하나라도 들어가면 알립니다. 띄어쓰기와 대소문자는 무시합니다.

## 로컬에서 실행

저장소 최상위 폴더에서 실행합니다.

```bash
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/pytest                         # 테스트
.venv/bin/python scripts/live_check.py   # 세 극장 사이트에서 실제로 목록을 가져오는지 확인
DISCORD_WEBHOOK_URL=... .venv/bin/python -m cinema_events
```

## 알아둘 점

- 처음 실행할 때는 알림 없이 현재 진행 중인 이벤트를 기록만 합니다. 그 뒤로 새로 올라온 것만 알립니다.
- 이미 본 이벤트는 `state/seen.json`에 기록되고, 워크플로가 바뀐 내용을 커밋합니다.
- GitHub Actions 예약 실행은 몇 분에서 수십 분까지 늦어질 수 있습니다.
- 한 극장이 3회 연속 수집에 실패하면 디스코드로 경고가 1번 옵니다. 극장 사이트가 개편되면 `src/cinema_events/sources/`의 수집기를 고쳐야 합니다.
- 알림이 오래 오지 않으면 Actions 탭에서 워크플로가 꺼져 있지 않은지 확인하세요. 공개 저장소에 60일간 활동이 없으면 GitHub가 예약 실행을 끕니다.
