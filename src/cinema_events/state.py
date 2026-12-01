import json
import os
from dataclasses import dataclass, field
from pathlib import Path

CHAINS = ("cgv", "megabox", "lotte")


class StateError(Exception):
    pass


@dataclass
class ChainState:
    seen: set[str] = field(default_factory=set)
    failures: int = 0
    initialized: bool = False


def load_state(path: Path) -> dict[str, ChainState]:
    state = {chain: ChainState() for chain in CHAINS}
    if not path.exists():
        return state
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        for chain in CHAINS:
            if chain in raw:
                item = raw[chain]
                state[chain] = ChainState(
                    seen={str(i) for i in item["seen"]},
                    failures=int(item["failures"]),
                    initialized=bool(item["initialized"]),
                )
    except (ValueError, TypeError, KeyError) as e:
        raise StateError(f"{path} 파일이 손상되었습니다: {e}") from e
    return state


def save_state(path: Path, state: dict[str, ChainState]) -> None:
    data = {
        chain: {
            "initialized": s.initialized,
            "failures": s.failures,
            "seen": sorted(s.seen),
        }
        for chain, s in state.items()
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)
