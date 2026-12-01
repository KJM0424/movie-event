import httpx


class SourceError(Exception):
    """극장 응답이 예상한 모양이 아닐 때."""


def json_body(response: httpx.Response) -> object:
    response.raise_for_status()
    try:
        return response.json()
    except ValueError as e:
        raise SourceError(f"JSON이 아닌 응답: {response.text[:100]!r}") from e


USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0 Safari/537.36"
)


def new_client() -> httpx.Client:
    return httpx.Client(timeout=20, headers={"User-Agent": USER_AGENT}, follow_redirects=True)
