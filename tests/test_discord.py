import json
from dataclasses import replace

import httpx

from cinema_events.discord import build_embed, send_events, send_warning
from cinema_events.models import Event

URL = "https://discord.test/webhook"
E = Event(
    "lotte",
    "1",
    "<슬픈 열대> 굿즈 상영회",
    "2026-12-12",
    "2026-12-15",
    "https://cf.lottecinema.co.kr/a.png",
    "https://www.lottecinema.co.kr/x?eventId=1",
)


def many(n):
    return [replace(E, event_id=str(i)) for i in range(n)]


def responses(*codes):
    """요청마다 차례로 돌려줄 응답."""
    it = iter(codes)

    def handler(request):
        code = next(it)
        if isinstance(code, httpx.Response):
            return code
        return httpx.Response(code)

    return handler


def test_build_embed():
    assert build_embed(E) == {
        "title": "[롯데시네마] <슬픈 열대> 굿즈 상영회",
        "url": E.url,
        "description": "기간: 2026-12-12 ~ 2026-12-15",
        "color": 0x1A8CFF,
        "image": {"url": "https://cf.lottecinema.co.kr/a.png"},
    }


def test_embed_without_image_or_dates():
    e = build_embed(replace(E, image_url=None, start_date="", end_date=""))
    assert "image" not in e and "description" not in e


def test_long_title_truncated_to_256():
    title = build_embed(replace(E, title="가" * 400))["title"]
    assert len(title) == 256 and title.endswith("…")


def test_sends_in_chunks_of_10(make_client):
    client, requests = make_client(responses(204, 204, 204))
    sent = send_events(client, URL, many(23), sleep=lambda s: None)
    assert [len(json.loads(r.content)["embeds"]) for r in requests] == [10, 10, 3]
    assert len(sent) == 23


def test_failed_chunk_is_not_returned(make_client):
    client, _ = make_client(responses(204, 500, 204))
    sent = send_events(client, URL, many(23), sleep=lambda s: None)
    assert [e.event_id for e in sent] == [str(i) for i in range(10)] + ["20", "21", "22"]


def test_retries_once_on_429(make_client):
    slept = []
    client, _ = make_client(responses(httpx.Response(429, json={"retry_after": 0.5}), 204))
    sent = send_events(client, URL, many(1), sleep=slept.append)
    assert 0.5 in slept and len(sent) == 1


def test_429_twice_counts_as_failure(make_client):
    client, _ = make_client(responses(httpx.Response(429, json={"retry_after": 0}), httpx.Response(429, json={})))
    assert send_events(client, URL, many(1), sleep=lambda s: None) == []


def test_network_error_returns_empty_not_raises(make_client):
    def handler(request):
        raise httpx.ConnectError("down")

    client, _ = make_client(handler)
    assert send_events(client, URL, many(3), sleep=lambda s: None) == []


def test_send_warning_posts_content(make_client):
    client, requests = make_client(responses(204, 500))
    assert send_warning(client, URL, "경고") is True
    assert json.loads(requests[0].content) == {"content": "경고"}
    assert send_warning(client, URL, "경고") is False


def test_no_events_makes_no_request(make_client):
    client, requests = make_client(responses())
    assert send_events(client, URL, [], sleep=lambda s: None) == []
    assert requests == []


def test_rejected_chunk_falls_back_to_one_by_one(make_client):
    # 3건 묶음이 400 → 1건씩 재전송, 그중 "1" 만 다시 400
    def handler(request):
        embeds = json.loads(request.content)["embeds"]
        if len(embeds) > 1 or embeds[0]["url"].endswith("bad"):
            return httpx.Response(400)
        return httpx.Response(204)

    events = [replace(E, event_id="0"), replace(E, event_id="1", url="https://x/bad"), replace(E, event_id="2")]
    client, requests = make_client(handler)
    handled = send_events(client, URL, events, sleep=lambda s: None)
    assert len(requests) == 4
    # 거부된 이벤트도 돌려줘서 기록되게 한다(계속 재시도해도 같은 결과라서)
    assert [e.event_id for e in handled] == ["0", "1", "2"]


def test_webhook_gone_is_not_recorded(make_client):
    client, _ = make_client(lambda r: httpx.Response(404))
    assert send_events(client, URL, many(3), sleep=lambda s: None) == []
