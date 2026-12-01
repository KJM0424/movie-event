import httpx
from bs4 import BeautifulSoup

from cinema_events.models import Event

LIST_URL = "https://www.megabox.co.kr/on/oh/ohe/Event/eventMngDiv.do"
TABS = ("CED01", "CED02", "CED03", "CED04", "CED05")
PAGE_SIZE = 100
MAX_PAGES = 10


def fetch(client: httpx.Client) -> list[Event]:
    events: dict[str, Event] = {}
    for tab in TABS:
        collected = 0
        for page in range(1, MAX_PAGES + 1):
            soup = BeautifulSoup(_request(client, tab, page), "html.parser")
            tot = soup.select_one("input#totCount")
            items = soup.select("a.eventBtn")
            for a in items:
                event = _to_event(a)
                events.setdefault(event.event_id, event)
            collected += len(items)
            if tot is None or not items or collected >= int(tot.get("value") or 0):
                break
    return list(events.values())


def _request(client: httpx.Client, tab: str, page: int) -> str:
    body = {
        "currentPage": str(page),
        "recordCountPerPage": str(PAGE_SIZE),
        "eventStatCd": "ONG",  # 진행 중
        "eventTitle": "",
        "eventDivCd": tab,
        "eventTyCd": "",
        "orderReqCd": "ONGlist",
    }
    headers = {
        "Content-Type": "application/json; charset=UTF-8",
        "Referer": "https://www.megabox.co.kr/event",
    }
    response = client.post(LIST_URL, json=body, headers=headers)
    response.raise_for_status()
    return response.text


def _to_event(a) -> Event:
    event_no = a["data-no"].strip()
    title = a.select_one("p.tit")
    img = a.select_one("p.img img")
    date = a.select_one("p.date")
    start, end = "", ""
    if date and "~" in date.get_text():
        start, end = (part.strip().replace(".", "-") for part in date.get_text().split("~", 1))
    return Event(
        chain="megabox",
        event_id=event_no,
        title=title.get_text(strip=True) if title else "",
        start_date=start,
        end_date=end,
        image_url=img.get("src") if img and img.get("src") else None,
        url=f"https://www.megabox.co.kr/event/detail?eventNo={event_no}",
    )
