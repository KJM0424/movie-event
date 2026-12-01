from collections.abc import Callable

import httpx

from cinema_events.models import Event
from cinema_events.sources import cgv, lotte, megabox  # noqa: F401 (cgv는 꺼 둠)
from cinema_events.sources.base import SourceError

# CGV는 GitHub Actions(해외 클라우드 IP)에서 403으로 막혀서 뺐다.
# 국내 IP에서 돌릴 때는 아래 줄을 다시 넣으면 된다: "cgv": cgv.fetch,
ALL: dict[str, Callable[[httpx.Client], list[Event]]] = {
    "megabox": megabox.fetch,
    "lotte": lotte.fetch,
}

__all__ = ["ALL", "SourceError"]
