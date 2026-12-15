"""Shared offline test helpers for agent-media unit tests."""

from __future__ import annotations

import base64
import contextlib
import io
import json
import os
import sys
import tempfile
from pathlib import Path

CLI_ROOT = Path(__file__).resolve().parent.parent
if str(CLI_ROOT) not in sys.path:
    sys.path.insert(0, str(CLI_ROOT))

from agent_media.cli import main as cli_main


def make_png_bytes(width: int = 64, height: int = 64, color: tuple = (120, 40, 200), mode: str = "RGB") -> bytes:
    from PIL import Image

    im = Image.new(mode, (width, height), color)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def make_png_file(path: Path, width: int = 64, height: int = 64, color: tuple = (120, 40, 200), mode: str = "RGB") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(make_png_bytes(width, height, color, mode))
    return path


def b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


class FakeHTTPResponse:
    def __init__(self, body: bytes | dict, status: int = 200):
        self._body = json.dumps(body).encode("utf-8") if isinstance(body, dict) else body
        self.status = status

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


@contextlib.contextmanager
def isolated_env(extra: dict[str, str] | None = None):
    """Run inside isolated config/data dirs with GEMINI_API_KEY stripped unless explicitly provided."""
    with tempfile.TemporaryDirectory(prefix="agent-media-test-") as td:
        root = Path(td)
        cfg = root / "config"
        data = root / "data"
        work = root / "work"
        cfg.mkdir()
        data.mkdir()
        work.mkdir()

        saved = dict(os.environ)
        try:
            for k in (
                "GEMINI_API_KEY",
                "AGENT_MEDIA_CONFIG_DIR",
                "AGENT_MEDIA_DATA_DIR",
                "AGENT_MEDIA_KEYS_FILE",
                "AGENT_MEDIA_LEDGER_PATH",
                "AGENT_MEDIA_MONTHLY_BUDGET_USD",
            ):
                os.environ.pop(k, None)
            os.environ["AGENT_MEDIA_CONFIG_DIR"] = str(cfg)
            os.environ["AGENT_MEDIA_DATA_DIR"] = str(data)
            if extra:
                for k, v in extra.items():
                    os.environ[k] = v
            yield {"root": root, "config": cfg, "data": data, "work": work}
        finally:
            os.environ.clear()
            os.environ.update(saved)


def run_cli(argv: list[str]) -> tuple[int, str, str]:
    out = io.StringIO()
    err = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            rc = cli_main(argv)
        except SystemExit as exc:
            rc = int(exc.code) if isinstance(exc.code, int) else 2
    return rc, out.getvalue(), err.getvalue()
