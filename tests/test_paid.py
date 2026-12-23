import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from vp import paid
from vp.store import Store, StoreError

GUARD = Path(__file__).parents[1] / ".claude" / "hooks" / "guard.py"
CALL = {"params": {"model": "auto", "prompt": "Un café", "duration": 5}}


@pytest.fixture
def store():
    store = Store("p")
    store.create("P", "b", "short", "en", 30)
    return store


def guard(arguments, tool="generate_video"):
    call = {"tool_name": f"mcp__00000000-0000-0000-0000-000000000000__{tool}", "tool_input": arguments}
    return subprocess.run([sys.executable, GUARD], input=json.dumps(call), text=True, capture_output=True).returncode


def prepare(store, arguments=CALL, credits=35.0, tool="generate_video"):
    return paid.prepare(store, store.load(), tool, arguments, credits, "A clip", None)


def test_only_an_approved_exact_call_passes_and_only_once(store):
    request = prepare(store)
    assert guard(CALL) == 2
    paid.approve(store, store.load(), [request])
    assert guard({"params": {**CALL["params"], "duration": 10}}) == 2
    assert guard(CALL, "generate_image") == 2
    assert guard({**CALL, "context": "a note"}) == 0
    assert paid.requests(store)[request]["status"] == "sent"
    assert guard(CALL) == 2


def test_two_calls_at_once_use_one_approval_once(store):
    paid.approve(store, store.load(), [prepare(store)])
    with ThreadPoolExecutor(4) as pool:
        assert sorted(pool.map(lambda _: guard(CALL), range(4))) == [0, 2, 2, 2]


def test_cap_counts_everything_that_might_be_charged(store):
    first = prepare(store, credits=150)
    paid.approve(store, store.load(), [first])
    guard(CALL)
    second = prepare(store, {"params": {"prompt": "other"}}, 60)
    with pytest.raises(StoreError, match="over its cap"):
        paid.approve(store, store.load(), [second])
    paid.finish(store, first, 120)
    paid.approve(store, store.load(), [second])
    assert paid.spent(store) == (120, 60)


def test_unknown_outcome_is_never_resent(store):
    request = prepare(store)
    paid.approve(store, store.load(), [request])
    guard(CALL)
    with pytest.raises(StoreError, match="already sent"):
        prepare(store)
    with pytest.raises(StoreError):
        paid.cancel(store, request)
    paid.fail(store, request, 0)
    assert paid.spent(store) == (0, 0)
    assert prepare(store) != request


def test_cancelled_approval_does_not_pass(store):
    request = prepare(store)
    paid.approve(store, store.load(), [request])
    paid.cancel(store, request)
    assert guard(CALL) == 2


def test_free_prices_are_only_for_uploads(store):
    with pytest.raises(StoreError, match="quote"):
        prepare(store, credits=0)
    upload = {"filename": "a.mp4"}
    paid.approve(store, store.load(), [prepare(store, upload, 0, "media_upload")])
    assert guard(upload, "media_upload") == 0


def test_approving_twice_in_one_command_counts_once(store):
    request = prepare(store, credits=150)
    paid.approve(store, store.load(), [request, request])
    assert paid.spent(store) == (0, 150)
