import re
import tomllib
from pathlib import Path


def load_keywords(path: Path) -> list[str]:
    with path.open("rb") as f:
        return list(tomllib.load(f).get("keywords", []))


def _normalize(text: str) -> str:
    return re.sub(r"\s+", "", text).casefold()


def matches(title: str, keywords: list[str]) -> bool:
    normalized = _normalize(title)
    return any(_normalize(k) in normalized for k in keywords if k.strip())
