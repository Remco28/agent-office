"""Configuration, secure API key resolution, and path helpers.

Key resolution order (never stored in any repo, never printed/logged/saved):
  1. --api-key-file <path>
  2. Provider env var (e.g. GEMINI_API_KEY)
  3. ~/.config/agent-media/keys.env (MUST have 0600 permissions; group/other access rejected)
"""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

from .errors import MediaAuthError, MediaUsageError

DEFAULT_MONTHLY_BUDGET_USD = 40.00


def config_dir() -> Path:
    override = os.environ.get("AGENT_MEDIA_CONFIG_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    base = Path(xdg).expanduser() if xdg else Path.home() / ".config"
    return base / "agent-media"


def data_dir() -> Path:
    override = os.environ.get("AGENT_MEDIA_DATA_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    xdg = os.environ.get("XDG_DATA_HOME", "").strip()
    base = Path(xdg).expanduser() if xdg else Path.home() / ".local" / "share"
    return base / "agent-media"


def keys_env_path() -> Path:
    override = os.environ.get("AGENT_MEDIA_KEYS_FILE", "").strip()
    if override:
        return Path(override).expanduser()
    return config_dir() / "keys.env"


def config_json_path() -> Path:
    return config_dir() / "config.json"


def ledger_path() -> Path:
    override = os.environ.get("AGENT_MEDIA_LEDGER_PATH", "").strip()
    if override:
        return Path(override).expanduser()
    return data_dir() / "ledger.jsonl"


def load_config() -> dict:
    p = config_json_path()
    if not p.is_file():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_config(cfg: dict) -> Path:
    p = config_json_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cfg, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return p


def get_monthly_budget_usd() -> float:
    env_val = os.environ.get("AGENT_MEDIA_MONTHLY_BUDGET_USD", "").strip()
    if env_val:
        try:
            val = float(env_val)
            if val < 0:
                raise ValueError
            return val
        except ValueError:
            raise MediaUsageError(
                f"AGENT_MEDIA_MONTHLY_BUDGET_USD must be a non-negative number, got {env_val!r}"
            ) from None
    cfg = load_config()
    if "monthly_budget_usd" in cfg:
        try:
            val = float(cfg["monthly_budget_usd"])
            if val >= 0:
                return val
        except (TypeError, ValueError):
            pass
    return DEFAULT_MONTHLY_BUDGET_USD


def set_monthly_budget_usd(amount: float) -> Path:
    if amount < 0:
        raise MediaUsageError("monthly budget cap must be >= 0")
    cfg = load_config()
    cfg["monthly_budget_usd"] = round(float(amount), 4)
    return save_config(cfg)


def _strip_quotes(val: str) -> str:
    val = val.strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
        return val[1:-1].strip()
    return val


def parse_env_file(text: str) -> dict[str, str]:
    """Parse KEY=VALUE lines (with optional `export ` prefix and quotes)."""
    parsed: dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        k, v = line.split("=", 1)
        key_name = k.strip()
        if key_name:
            parsed[key_name] = _strip_quotes(v)
    return parsed


def _check_secure_permissions(path: Path) -> None:
    """Ensure a keys.env file is not readable/writable/executable by group or others (0600 or stricter)."""
    st = path.stat()
    mode = stat.S_IMODE(st.st_mode)
    if mode & 0o077:
        raise MediaAuthError(
            f"refusing to read {path}: insecure permissions {oct(mode)} "
            f"(must be 0600 with no group/other access; fix with: chmod 600 {path})"
        )


def load_api_key(env_var: str, key_file: str | None = None) -> tuple[str, str]:
    """Resolve an API key and return (secret_value, safe_source_label).

    Lookup order:
      1. --api-key-file <path> (supports raw single-line key OR KEY=VALUE format)
      2. os.environ[env_var]
      3. ~/.config/agent-media/keys.env (requires 0600 permissions)

    Never embeds the secret in returned source labels or error messages.
    """
    if key_file:
        p = Path(key_file).expanduser()
        if not p.is_file():
            raise MediaAuthError(f"--api-key-file not found: {p}")
        text = p.read_text(encoding="utf-8").strip()
        if not text:
            raise MediaAuthError(f"--api-key-file is empty: {p}")
        env_map = parse_env_file(text)
        if env_var in env_map and env_map[env_var]:
            return env_map[env_var], f"api-key-file:{p}"
        # Fall back to single-line raw key if file has no KEY=VALUE entries
        lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")]
        if len(lines) == 1 and "=" not in lines[0]:
            return _strip_quotes(lines[0]), f"api-key-file:{p}"
        raise MediaAuthError(
            f"--api-key-file {p} did not contain {env_var} or a single raw API key"
        )

    env_val = os.environ.get(env_var, "").strip()
    if env_val:
        return env_val, f"env:{env_var}"

    kf = keys_env_path()
    if kf.exists():
        if not kf.is_file():
            raise MediaAuthError(f"keys path is not a regular file: {kf}")
        _check_secure_permissions(kf)
        env_map = parse_env_file(kf.read_text(encoding="utf-8"))
        val = env_map.get(env_var, "").strip()
        if val:
            return val, f"keys.env:{kf}"

    raise MediaAuthError(
        f"no API key found for {env_var}. Provide --api-key-file <path>, "
        f"export {env_var}=..., or store {env_var}=... in {kf} (chmod 600), "
        f"or pass --dry-run to inspect without network calls."
    )


def sanitize_secret(text: str, secret: str | None) -> str:
    """Scrub any accidental occurrence of an API key from error text or logs."""
    if not text or not secret:
        return text
    return text.replace(secret, "<redacted>")
