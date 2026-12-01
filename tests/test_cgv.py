import httpx
import pytest

from cinema_events.models import Event
from cinema_events.sources import SourceError
from cinema_events.sources.cgv import fetch

ITEM = {
    "evntNo": "202611091775",
    "evntNm": " 아티스트 뱃지 [이성과 감성] ",
    "evntStartDt": "2026-10-28 00:00:00",
    "evntEndDt": "2026-11-30 23:59:59",
    "mduBanrPhyscFilePathnm": "cgvpomscontent/ips/evnt/2026/1023",
    "mduBanrPhyscFnm": "fed4.png",
}


def ok(items, total):
    return httpx.Response(200, json={"statusCode": 0, "data": {"totalCount": total, "list": items}})


def test_maps_fields(make_client):
    client, _ = make_client(lambda r: ok([ITEM], 1))
    assert fetch(client) == [
        Event(
            "cgv",
            "202611091775",
            "아티스트 뱃지 [이성과 감성]",
            "2026-10-28",
            "2026-11-30",
            "https://cdn.cgv.co.kr/cgvpomscontent/ips/evnt/2026/1023/fed4.png",
            "https://cgv.co.kr/evt/eventDetail?evntNo=202611091775",
        )
    ]


def test_requests_ongoing_only(make_client):
    client, requests = make_client(lambda r: ok([ITEM], 1))
    fetch(client)
    params = requests[0].url.params
    assert params["expnYn"] == "N" and params["coCd"] == "A420"


def test_paginates_until_total(make_client):
    def handler(request):
        start = int(request.url.params["startRow"])
        n = 100 if start == 0 else 50
        return ok([{**ITEM, "evntNo": str(start + i)} for i in range(n)], 150)

    client, requests = make_client(handler)
    events = fetch(client)
    assert [r.url.params["startRow"] for r in requests] == ["0", "100"]
    assert len(events) == 150


def test_missing_image_gives_none(make_client):
    client, _ = make_client(lambda r: ok([{**ITEM, "mduBanrPhyscFnm": None}], 1))
    assert fetch(client)[0].image_url is None


def test_bad_status_raises_source_error(make_client):
    client, _ = make_client(lambda r: httpx.Response(200, json={"statusCode": -1, "data": None}))
    with pytest.raises(SourceError):
        fetch(client)


def test_non_json_raises_source_error(make_client):
    client, _ = make_client(lambda r: httpx.Response(200, text="<html>차단</html>"))
    with pytest.raises(SourceError):
        fetch(client)
