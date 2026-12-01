import json
import re

import httpx

from cinema_events.models import Event
from cinema_events.sources.base import SourceError, json_body

LIST_URL = "https://www.lottecinema.co.kr/LCWS/Event/EventData.aspx"
PAGE_SIZE = 100
MAX_PAGES = 10


def fetch(client: httpx.Client) -> list[Event]:
    events: dict[str, Event] = {}
    for page in range(1, MAX_PAGES + 1):
        param_list = {
            "MethodName": "GetEventLists",
            "channelType": "HO",
            "osType": "W",
            "osVersion": "Mozilla/5.0",
            "EventClassificationCode": "0",  # 전체 분류
            "SearchText": "",
            "CinemaID": "",
            "PageNo": page,
            "PageSize": PAGE_SIZE,
            "MemberNo": "0",
        }
        response = client.post(
            LIST_URL,
            data={"paramList": json.dumps(param_list, ensure_ascii=False)},
            headers={"Referer": "https://www.lottecinema.co.kr/NLCHS/Event"},
        )
        body = json_body(response)
        if not isinstance(body, dict) or body.get("IsOK") != "true" or not isinstance(body.get("Items"), list):
            raise SourceError(f"롯데시네마 응답 이상: {str(body)[:200]}")
        for item in body["Items"]:
            event = _to_event(item)
            events.setdefault(event.event_id, event)
        if not body["Items"] or len(events) >= int(body.get("TotalCount") or 0):
            break
    return list(events.values())


def _image_url(raw: str | None) -> str | None:
    if not raw:
        return None
    url = re.sub(r"^http://", "https://", raw.strip())
    return re.sub(r"^(https://[^/]+)/+", r"\1/", url)


def _to_event(item: dict) -> Event:
    event_id = str(item["EventID"])
    return Event(
        chain="lotte",
        event_id=event_id,
        title=(item.get("EventName") or "").strip(),
        start_date=(item.get("ProgressStartDate") or "").replace(".", "-"),
        end_date=(item.get("ProgressEndDate") or "").replace(".", "-"),
        image_url=_image_url(item.get("ImageUrl")),
        url=f"https://www.lottecinema.co.kr/NLCHS/Event/EventTemplateInfo?eventId={event_id}",
    )
