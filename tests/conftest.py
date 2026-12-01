import httpx
import pytest


@pytest.fixture
def make_client():
    """handler(request) -> httpx.Response 를 받아 (client, 기록된 요청 목록) 을 돌려준다."""

    def _make(handler):
        requests: list[httpx.Request] = []

        def _record(request):
            requests.append(request)
            return handler(request)

        return httpx.Client(transport=httpx.MockTransport(_record)), requests

    return _make
