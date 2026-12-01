import os
import sys
from collections.abc import Callable
from functools import partial
from pathlib import Path

from cinema_events import discord
from cinema_events.filter import load_keywords, matches
from cinema_events.models import Event
from cinema_events.sources import ALL
from cinema_events.sources.base import new_client
from cinema_events.state import ChainState, StateError, load_state, save_state

FAILURE_ALERT_AT = 3


def run(
    *,
    state_path: Path,
    keywords: list[str],
    sources: dict[str, Callable[[], list[Event]]],
    send_events: Callable[[list[Event]], list[Event]],
    send_warning: Callable[[str], bool],
) -> None:
    state = load_state(state_path)
    try:
        for chain, fetch in sources.items():
            try:
                _process(chain, fetch, state[chain], keywords, send_events, send_warning)
            except Exception as e:  # 예상 못한 오류도 다른 극장과 기록 저장을 막지 않는다
                print(f"{chain}: 처리 중 오류 - {type(e).__name__}: {e}", file=sys.stderr)
    finally:
        save_state(state_path, state)


def _process(
    chain: str,
    fetch: Callable[[], list[Event]],
    chain_state: ChainState,
    keywords: list[str],
    send_events: Callable[[list[Event]], list[Event]],
    send_warning: Callable[[str], bool],
) -> None:
    try:
        events = fetch()
        if not events:
            raise ValueError("이벤트가 0건입니다")
    except Exception as e:
        chain_state.failures += 1
        print(f"{chain}: 수집 실패({chain_state.failures}회 연속) - {type(e).__name__}: {e}")
        if chain_state.failures == FAILURE_ALERT_AT:
            name = discord.CHAINS[chain][0]
            send_warning(f"⚠️ {name} 이벤트 수집이 {FAILURE_ALERT_AT}회 연속 실패했습니다: {type(e).__name__}: {str(e)[:200]}")
        return

    chain_state.failures = 0
    unique = list({e.event_id: e for e in events}.values())

    if not chain_state.initialized:
        # 첫 실행은 이미 진행 중인 이벤트를 알리지 않고 기록만 한다
        chain_state.seen = {e.event_id for e in unique}
        chain_state.initialized = True
        print(f"{chain}: 전체 {len(unique)}, 첫 실행이라 기록만 함")
        return

    new = [e for e in unique if e.event_id not in chain_state.seen]
    wanted = [e for e in new if matches(e.title, keywords)]
    sent = send_events(wanted) if wanted else []
    wanted_ids = {e.event_id for e in wanted}
    # 전송에 실패한 이벤트는 기록하지 않아 다음 실행에 다시 보낸다
    chain_state.seen |= {e.event_id for e in new if e.event_id not in wanted_ids}
    chain_state.seen |= {e.event_id for e in sent}
    print(f"{chain}: 전체 {len(unique)}, 새 이벤트 {len(new)}, 알림 {len(sent)}/{len(wanted)}")


def main() -> int:
    webhook_url = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    if not webhook_url:
        print("DISCORD_WEBHOOK_URL 환경변수가 없습니다. README의 설정 방법을 참고하세요.", file=sys.stderr)
        return 2
    root = Path.cwd()
    with new_client() as client:
        try:
            run(
                state_path=root / "state" / "seen.json",
                keywords=load_keywords(root / "config.toml"),
                sources={chain: partial(fetch, client) for chain, fetch in ALL.items()},
                send_events=partial(discord.send_events, client, webhook_url),
                send_warning=partial(discord.send_warning, client, webhook_url),
            )
        except StateError as e:
            print(e, file=sys.stderr)
            return 1
    return 0
