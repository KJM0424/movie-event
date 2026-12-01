import json
from urllib.parse import parse_qs

import httpx
import pytest

from cinema_events.models import Event
from cinema_events.sources import SourceError
from cinema_events.sources.lotte import fetch

ITEM = {
    "EventID": "401010016926050",
    "EventName": "<슬픈 열대> 굿즈 상영회",
    "ProgressStartDate": "2026.12.12",
    "ProgressEndDate": "2026.12.15",
    "ImageUrl": "http://cf.lottecinema.co.kr//Media/Event/3ce0.png",
}


def params_of(request):
    return json.loads(parse_qs(request.content.decode())["paramList"][0])


def ok(items, total):
    return httpx.Response(200, json={"IsOK": "true", "TotalCount": total, "Items": items})


def test_maps_fields(make_client):
    client, _ = make_client(lambda r: ok([ITEM], 1))
    assert fetch(client) == [
        Event(
            "lotte",
            "401010016926050",
            "<슬픈 열대> 굿즈 상영회",
            "2026-12-12",
            "2026-12-15",
            "https://cf.lottecinema.co.kr/Media/Event/3ce0.png",
            "https://www.lottecinema.co.kr/NLCHS/Event/EventTemplateInfo?eventId=401010016926050",
        )
    ]


def test_sends_paramlist_form(make_client):
    client, requests = make_client(lambda r: ok([ITEM], 1))
    fetch(client)
    p = params_of(requests[0])
    assert p["MethodName"] == "GetEventLists" and p["EventClassificationCode"] == "0" and p["PageSize"] == 100


def test_paginates_until_total(make_client):
    def handler(request):
        page_no = params_of(request)["PageNo"]
        n = 100 if page_no == 1 else 9
        return ok([{**ITEM, "EventID": f"{page_no}-{i}"} for i in range(n)], 109)

    client, requests = make_client(handler)
    assert len(fetch(client)) == 109
    assert [params_of(r)["PageNo"] for r in requests] == [1, 2]


def test_not_ok_raises_source_error(make_client):
    client, _ = make_client(lambda r: httpx.Response(200, json={"IsOK": "false", "Items": None}))
    with pytest.raises(SourceError):
        fetch(client)


def test_non_json_raises_source_error(make_client):
    client, _ = make_client(lambda r: httpx.Response(200, text="<html>점검 중</html>"))
    with pytest.raises(SourceError):
        fetch(client)
