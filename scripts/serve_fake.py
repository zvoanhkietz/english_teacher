"""Serve the built UI with fake engines (no models, no Claude). Used by `make fake` and E2E.

Port comes from TUTOR_PORT (default 8787) so E2E can run beside a real server.
"""

import os

import uvicorn

from tutor.config import Settings
from tutor.main import create_app

if __name__ == "__main__":
    port = int(os.environ.get("TUTOR_PORT", "8787"))
    origins = (f"http://localhost:{port}", f"http://127.0.0.1:{port}")
    settings = Settings(
        _env_file=None,
        fake=True,
        port=port,
        allowed_origins=origins,
        journal_dir=None,  # tests must not mix into the real lesson journals
        debug_audio_dir=None,
        db_path=None,  # in memory: every run starts with no profiles
        eval_min_turns=1,  # e2e lessons are short: grade them anyway
        ready_check=False,  # the browser tests start with her greeting and never fall silent
        leave_after_s=None,
        eval_min_seconds=0,
        stun_servers=(),  # the direct path uses this Mac's own addresses: tests stay offline
        live_needs_course=False,  # the browser tests start lessons without paying for a course
    )
    uvicorn.run(create_app(settings), host="127.0.0.1", port=port)
