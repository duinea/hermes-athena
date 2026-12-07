import fcntl
import threading
import time
from contextlib import ExitStack
from unittest.mock import MagicMock

from packages.runtime import gpu_slot


def test_waiting_worker_enters_only_after_other_app_releases(tmp_path, monkeypatch):
    for name in ("slot", "hermes", "athena", "waiting-hermes", "waiting-athena"):
        (tmp_path / name).touch()
    monkeypatch.setattr(gpu_slot, "DIRECTORY", tmp_path)
    monkeypatch.setenv("APP", "athena")
    client = MagicMock()
    monkeypatch.setattr(gpu_slot.httpx, "Client", lambda **kwargs: client)
    states = []

    def acquire():
        with gpu_slot.job_slot():
            states.append(gpu_slot.status())

    with ExitStack() as stack:
        gpu_slot.lock(stack, "slot", fcntl.LOCK_EX)
        gpu_slot.lock(stack, "hermes", fcntl.LOCK_EX)
        thread = threading.Thread(target=acquire)
        thread.start()
        deadline = time.monotonic() + 2
        while not gpu_slot.status()["waiting"] and time.monotonic() < deadline:
            time.sleep(0.01)
        assert gpu_slot.status() == {"shared": True, "owner": "hermes", "waiting": ["athena"]}
        assert not states
    thread.join(timeout=2)
    assert states == [{"shared": True, "owner": "athena", "waiting": []}]
    assert gpu_slot.status() == {"shared": True, "owner": None, "waiting": []}
