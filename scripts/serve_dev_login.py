"""Serve the real teacher on the developer's Keychain (Team) login, ignoring .env.

For development checks only; the personal token in .env is for real lessons (`make start`).
Port comes from TUTOR_PORT (default 8787) so checks can run beside a real lesson.
"""

import os
import sys

import uvicorn

from tutor.config import Settings
from tutor.logging_setup import configure_logging
from tutor.main import create_app

if __name__ == "__main__":
    if os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"):
        sys.exit("unset CLAUDE_CODE_OAUTH_TOKEN: dev checks must use the Keychain login")
    port = int(os.environ.get("TUTOR_PORT", "8787"))
    origins = (f"http://localhost:{port}", f"http://127.0.0.1:{port}")
    configure_logging()
    # in memory: developer checks must never write into the real learner database
    settings = Settings(_env_file=None, port=port, allowed_origins=origins, db_path=None)
    uvicorn.run(create_app(settings), host="127.0.0.1", port=port, log_level="warning")
