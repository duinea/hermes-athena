"""One physical GPU on the single-node lab. Kernel locks survive coordinator restarts."""

import fcntl
import os
from contextlib import contextmanager, ExitStack
from pathlib import Path

import httpx

DIRECTORY = Path("/run/lab-gpu")


def enabled():
    return DIRECTORY.is_dir()


def lock(stack, name, mode):
    handle = stack.enter_context((DIRECTORY / name).open("rb"))
    fcntl.flock(handle, mode)
    return handle


def status():
    if not enabled():
        return {"shared": False}

    def held(name):
        try:
            with ExitStack() as stack:
                lock(stack, name, fcntl.LOCK_SH | fcntl.LOCK_NB)
            return False
        except BlockingIOError:
            return True

    apps = ("hermes", "athena")
    return {
        "shared": True,
        "owner": next((app for app in apps if held(app)), None),
        "waiting": [app for app in apps if held("waiting-" + app)],
    }


@contextmanager
def job_slot():
    if not enabled():
        yield
        return
    app = os.environ["APP"]
    with ExitStack() as stack:
        waiting = lock(stack, "waiting-" + app, fcntl.LOCK_EX)
        lock(stack, "slot", fcntl.LOCK_EX)
        lock(stack, app, fcntl.LOCK_EX)
        fcntl.flock(waiting, fcntl.LOCK_UN)
        with httpx.Client(base_url="http://ollama:11434", timeout=120, trust_env=False) as client:
            client.post("/slot/enter").raise_for_status()
            try:
                yield
            finally:
                client.post("/slot/leave").raise_for_status()
