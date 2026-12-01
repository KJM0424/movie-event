import pytest

from cinema_events.main import run
from cinema_events.models import Event
from cinema_events.state import ChainState, load_state, save_state

KW = ["굿즈"]


def ev(chain, event_id, title):
    return Event(chain, event_id, title, "2026-12-01", "2026-12-07", None, f"https://x/{event_id}")


class Fake:
    def __init__(self, deliver=True):
        self.sent: list[list[Event]] = []
        self.warned: list[str] = []
        self.deliver = deliver

    def send_events(self, events):
        self.sent.append(events)
        return list(events) if self.deliver else []

    def send_warning(self, text):
        self.warned.append(text)
        return True


@pytest.fixture
def path(tmp_path):
    return tmp_path / "seen.json"


def seed(path, **chains):
    st = load_state(path)
    st.update(chains)
    save_state(path, st)


def go(path, fake, sources):
    run(state_path=path, keywords=KW, sources=sources, send_events=fake.send_events, send_warning=fake.send_warning)
    return load_state(path)


def ok(*events):
    return lambda: list(events)


def boom():
    raise RuntimeError("blocked")


def test_first_run_records_without_notifying(path):
    fake = Fake()
    st = go(path, fake, {"cgv": ok(ev("cgv", "A", "굿즈A"), ev("cgv", "B", "할인B"))})
    assert fake.sent == [] or fake.sent == [[]]
    assert st["cgv"].seen == {"A", "B"} and st["cgv"].initialized


def test_second_run_notifies_only_new_matching(path):
    seed(path, cgv=ChainState(seen={"A"}, initialized=True))
    fake = Fake()
    st = go(path, fake, {"cgv": ok(ev("cgv", "A", "굿즈A"), ev("cgv", "C", "굿즈C"), ev("cgv", "D", "할인D"))})
    assert [[e.event_id for e in batch] for batch in fake.sent] == [["C"]]
    assert st["cgv"].seen == {"A", "C", "D"}


def test_unsent_events_are_retried_next_run(path):
    seed(path, cgv=ChainState(seen={"A"}, initialized=True))
    st = go(path, Fake(deliver=False), {"cgv": ok(ev("cgv", "C", "굿즈C"), ev("cgv", "D", "할인D"))})
    assert "C" not in st["cgv"].seen and "D" in st["cgv"].seen


def test_one_chain_failing_does_not_block_others(path):
    seed(path, megabox=ChainState(seen=set(), initialized=True))
    fake = Fake()
    st = go(path, fake, {"cgv": boom, "megabox": ok(ev("megabox", "M", "굿즈M"))})
    assert [e.event_id for batch in fake.sent for e in batch] == ["M"]
    assert st["cgv"].failures == 1


def test_empty_result_counts_as_failure(path):
    seed(path, lotte=ChainState(seen={"L"}, initialized=True))
    st = go(path, Fake(), {"lotte": ok()})
    assert st["lotte"] == ChainState(seen={"L"}, failures=1, initialized=True)


def test_warns_once_on_third_consecutive_failure(path):
    seed(path, cgv=ChainState(failures=2))
    fake = Fake()
    st = go(path, fake, {"cgv": boom})
    assert len(fake.warned) == 1 and "CGV" in fake.warned[0]
    assert st["cgv"].failures == 3

    fake = Fake()
    st = go(path, fake, {"cgv": boom})
    assert fake.warned == [] and st["cgv"].failures == 4


def test_success_resets_failures(path):
    seed(path, cgv=ChainState(failures=5, initialized=True))
    st = go(path, Fake(), {"cgv": ok(ev("cgv", "A", "할인"))})
    assert st["cgv"].failures == 0


def test_chain_that_failed_on_first_run_initializes_silently_later(path):
    go(path, Fake(), {"cgv": ok(ev("cgv", "A", "굿즈")), "megabox": boom})
    fake = Fake()
    st = go(path, fake, {"cgv": ok(ev("cgv", "A", "굿즈")), "megabox": ok(ev("megabox", "1", "굿즈1"), ev("megabox", "2", "굿즈2"))})
    assert [e for batch in fake.sent for e in batch] == []
    assert st["megabox"].initialized and st["megabox"].seen == {"1", "2"}


def test_duplicate_ids_in_one_fetch_notify_once(path):
    seed(path, cgv=ChainState(initialized=True))
    fake = Fake()
    go(path, fake, {"cgv": ok(ev("cgv", "X", "굿즈"), ev("cgv", "X", "굿즈"))})
    assert [e.event_id for batch in fake.sent for e in batch] == ["X"]


def test_state_saved_even_if_a_chain_raises_unexpectedly(path):
    seed(path, megabox=ChainState(initialized=True))

    class Exploding(Fake):
        def send_events(self, events):
            if events and events[0].chain == "megabox":
                raise RuntimeError("unexpected")
            return super().send_events(events)

    st = go(path, Exploding(), {"cgv": ok(ev("cgv", "A", "굿즈")), "megabox": ok(ev("megabox", "M", "굿즈"))})
    assert st["cgv"].seen == {"A"}
    assert st["megabox"].failures == 0 and "M" not in st["megabox"].seen
