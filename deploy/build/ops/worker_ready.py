"""Check the queue schema, application volume and key mount before serving jobs."""
import os
from pathlib import Path
from packages.runtime.db import tx

if not os.access(os.environ["DATA_DIR"], os.W_OK):
    raise SystemExit(1)
if not any(Path(os.environ["KEY_DIR"]).glob("*.pem")):
    raise SystemExit(1)
with tx() as cur:
    cur.execute("select 1 from jobs where 1=0")
