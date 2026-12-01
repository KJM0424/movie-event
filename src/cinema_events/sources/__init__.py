from collections.abc import Callable

import httpx

from cinema_events.models import Event
from cinema_events.sources import cgv, lotte, megabox
from cinema_events.sources.base import SourceError

ALL: dict[str, Callable[[httpx.Client], list[Event]]] = {
    "cgv": cgv.fetch,
    "megabox": megabox.fetch,
    "lotte": lotte.fetch,
}

__all__ = ["ALL", "SourceError"]
