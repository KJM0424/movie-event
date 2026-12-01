import json

import httpx

from cinema_events.models import Event
from cinema_events.sources.megabox import fetch

EMPTY = "<div></div>"


def page(items, tot, date=" 2026.12.05 ~ 2026.12.06 "):
    date_html = f'<p class="date">{date}</p>' if date is not None else ""
    lis = "".join(
        f"""<li><a href="#" data-no="{no}" class="eventBtn">
        <p class="img"><img src="https://img.megabox.co.kr/e/{no}.jpg"></p>
        <p class="tit"> {t} </p>{date_html}</a></li>"""
        for no, t in items
    )
    return (
        f'<input type="hidden" id="totCount" name="totCount" value="{tot}" />'
        f'<div class="event-list"><ul>{lis}</ul></div>'
    )


def by_tab(pages):
    """pages: {탭: {페이지번호: html}}"""

    def handler(request):
        body = json.loads(request.content)
        html = pages.get(body["eventDivCd"], {}).get(int(body["currentPage"]), EMPTY)
        return httpx.Response(200, text=html)

    return handler


def test_maps_fields(make_client):
    client, _ = make_client(by_tab({"CED01": {1: page([("21746", "메가박스 아트그라피 &lt;천년여우&gt;")], 1)}}))
    assert fetch(client) == [
        Event(
            "megabox",
            "21746",
            "메가박스 아트그라피 <천년여우>",
            "2026-12-05",
            "2026-12-06",
            "https://img.megabox.co.kr/e/21746.jpg",
            "https://www.megabox.co.kr/event/detail?eventNo=21746",
        )
    ]


def test_calls_all_five_tabs(make_client):
    client, requests = make_client(by_tab({}))
    fetch(client)
    assert {json.loads(r.content)["eventDivCd"] for r in requests} == {"CED01", "CED02", "CED03", "CED04", "CED05"}


def test_dedupes_across_tabs(make_client):
    p = page([("1", "굿즈")], 1)
    client, _ = make_client(by_tab({"CED01": {1: p}, "CED03": {1: p}}))
    assert len(fetch(client)) == 1


def test_paginates_within_tab(make_client):
    p1 = page([(str(i), "t") for i in range(100)], 150)
    p2 = page([(str(i), "t") for i in range(100, 150)], 150)
    client, requests = make_client(by_tab({"CED01": {1: p1, 2: p2}}))
    assert len(fetch(client)) == 150
    pages = [json.loads(r.content)["currentPage"] for r in requests if json.loads(r.content)["eventDivCd"] == "CED01"]
    assert pages == ["1", "2"]


def test_tab_without_totcount_is_empty(make_client):
    client, requests = make_client(by_tab({}))
    assert fetch(client) == []
    assert len(requests) == 5


def test_missing_date_gives_empty_strings(make_client):
    client, _ = make_client(by_tab({"CED01": {1: page([("1", "굿즈")], 1, date=None)}}))
    e = fetch(client)[0]
    assert e.start_date == "" and e.end_date == ""
