from dataclasses import dataclass


@dataclass(frozen=True)
class Event:
    chain: str
    event_id: str
    title: str
    start_date: str  # YYYY-MM-DD, 모르면 ""
    end_date: str
    image_url: str | None
    url: str
