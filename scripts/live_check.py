"""세 극장 사이트에 실제로 요청해서 수집기가 동작하는지 확인한다."""

import sys
from pathlib import Path

from cinema_events.filter import load_keywords, matches
from cinema_events.sources import ALL
from cinema_events.sources.base import new_client

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    keywords = load_keywords(ROOT / "config.toml")
    ok = True
    with new_client() as client:
        for chain, fetch in ALL.items():
            try:
                events = fetch(client)
            except Exception as e:  # 한 극장이 실패해도 나머지는 확인한다
                print(f"{chain}: 실패 - {type(e).__name__}: {e}")
                ok = False
                continue
            wanted = [e for e in events if matches(e.title, keywords)]
            print(f"{chain}: 전체 {len(events)}건, 키워드 통과 {len(wanted)}건")
            for e in wanted[:5]:
                print(f"  - {e.title} ({e.start_date} ~ {e.end_date})")
            if events:
                print(f"  url: {events[0].url}")
                print(f"  image: {events[0].image_url}")
            else:
                ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
