import httpx

from cinema_events.models import Event
from cinema_events.sources.base import SourceError, json_body

LIST_URL = "https://cgv.co.kr/api/v1/content/event/evt/evt/searchEvtListForPage"
PAGE_SIZE = 100
MAX_PAGES = 20


def fetch(client: httpx.Client) -> list[Event]:
    events: dict[str, Event] = {}
    for page in range(MAX_PAGES):
        params = {
            "coCd": "A420",
            "evntCtgryLclsCd": "",
            "evntCtgryMclsCd": "",
            "evntCtgrySclsCd": "",
            "sscnsChoiYn": "N",
            "siteLst": "",
            "expnYn": "N",  # 진행 중인 이벤트만
            "expoChnlCd": "01",
            "custNo": "",
            "startRow": str(page * PAGE_SIZE),
            "listCount": str(PAGE_SIZE),
        }
        headers = {
            "Accept": "application/json",
            "Accept-Language": "ko-KR",
            "Referer": "https://cgv.co.kr/",
        }
        body = json_body(client.get(LIST_URL, params=params, headers=headers))
        data = body.get("data") if isinstance(body, dict) else None
        if not isinstance(data, dict) or body.get("statusCode") != 0 or not isinstance(data.get("list"), list):
            raise SourceError(f"CGV 응답 이상: {str(body)[:200]}")
        for item in data["list"]:
            event = _to_event(item)
            events.setdefault(event.event_id, event)
        if not data["list"] or len(events) >= int(data.get("totalCount") or 0):
            break
    return list(events.values())


def _to_event(item: dict) -> Event:
    evnt_no = str(item["evntNo"])
    path, name = item.get("mduBanrPhyscFilePathnm"), item.get("mduBanrPhyscFnm")
    return Event(
        chain="cgv",
        event_id=evnt_no,
        title=(item.get("evntNm") or "").strip(),
        start_date=(item.get("evntStartDt") or "")[:10],
        end_date=(item.get("evntEndDt") or "")[:10],
        image_url=f"https://cdn.cgv.co.kr/{path}/{name}" if path and name else None,
        url=f"https://cgv.co.kr/evt/eventDetail?evntNo={evnt_no}",
    )
