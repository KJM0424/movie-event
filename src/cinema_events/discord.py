import sys
import time
from collections.abc import Callable

import httpx

from cinema_events.models import Event

CHAINS = {
    "cgv": ("CGV", 0xE71A0F),
    "megabox": ("메가박스", 0x503396),
    "lotte": ("롯데시네마", 0x1A8CFF),
}
CHUNK_SIZE = 10  # 디스코드 메시지 1개당 임베드 최대 개수
TITLE_LIMIT = 256


def build_embed(event: Event) -> dict:
    name, color = CHAINS[event.chain]
    title = f"[{name}] {event.title}"
    if len(title) > TITLE_LIMIT:
        title = title[: TITLE_LIMIT - 1] + "…"
    embed: dict = {"title": title, "url": event.url}
    if event.start_date or event.end_date:
        embed["description"] = f"기간: {event.start_date} ~ {event.end_date}"
    embed["color"] = color
    if event.image_url:
        embed["image"] = {"url": event.image_url}
    return embed


def send_events(
    client: httpx.Client,
    webhook_url: str,
    events: list[Event],
    sleep: Callable[[float], None] = time.sleep,
) -> list[Event]:
    """처리가 끝난 이벤트를 돌려준다. 다음 실행에 다시 보내야 하는 것은 빠진다.

    디스코드가 내용을 거부한(400) 이벤트는 다시 보내도 같은 결과라서 처리된 것으로 친다.
    """
    handled: list[Event] = []
    for i in range(0, len(events), CHUNK_SIZE):
        if i:
            sleep(1)
        chunk = events[i : i + CHUNK_SIZE]
        result = _post(client, webhook_url, {"embeds": [build_embed(e) for e in chunk]}, sleep)
        if result == REJECTED and len(chunk) > 1:
            # 묶음 안의 한 건 때문에 나머지까지 막히지 않도록 1건씩 다시 보낸다
            for event in chunk:
                sleep(1)
                single = _post(client, webhook_url, {"embeds": [build_embed(event)]}, sleep)
                if single == REJECTED:
                    print(f"디스코드가 거부해 건너뜀: {event.chain} {event.event_id} {event.title}", file=sys.stderr)
                if single != FAILED:
                    handled.append(event)
        elif result != FAILED:
            handled.extend(chunk)
    return handled


def send_warning(client: httpx.Client, webhook_url: str, text: str) -> bool:
    return _post(client, webhook_url, {"content": text}, time.sleep) == OK


OK, REJECTED, FAILED = "ok", "rejected", "failed"


def _post(client: httpx.Client, webhook_url: str, payload: dict, sleep: Callable[[float], None]) -> str:
    for attempt in range(2):
        try:
            response = client.post(webhook_url, json=payload)
        except httpx.HTTPError as e:
            # 예외 메시지에 웹훅 주소가 들어갈 수 있어 종류만 남긴다
            print(f"디스코드 전송 실패: {type(e).__name__}", file=sys.stderr)
            return FAILED
        if response.is_success:
            return OK
        if response.status_code == 429 and attempt == 0:
            sleep(_retry_after(response))
            continue
        print(f"디스코드 전송 실패: HTTP {response.status_code}", file=sys.stderr)
        return REJECTED if response.status_code == 400 else FAILED
    return FAILED


def _retry_after(response: httpx.Response) -> float:
    try:
        return float(response.json().get("retry_after", 2))
    except (ValueError, AttributeError, TypeError):
        return 2.0
