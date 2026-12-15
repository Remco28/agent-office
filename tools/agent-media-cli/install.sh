#!/usr/bin/env bash
#
# tools/agent-media-cli/install.sh — install agent-media on this machine.
# Idempotent: symlinks ~/.local/bin/agent-media, prepares config/data dirs,
# and registers agent-media in Agent Office (`office tools add`) when available.
#
# Usage:
#   ./tools/agent-media-cli/install.sh [--by <office-author>] [--no-office]
#
set -euo pipefail

cli_root="$(cd "$(dirname "$0")" && pwd)"
by_author=""
register_office=1

while [[ $# -gt 0 ]]; do
  case "$1" in
    --by)
      by_author="${2:?--by requires an author name}"
      shift 2
      ;;
    --no-office)
      register_office=0
      shift
      ;;
    -h|--help)
      sed -n '2,10p' "$0"
      exit 0
      ;;
    *)
      echo "unknown argument: $1 (try --help)" >&2
      exit 2
      ;;
  esac
done

command -v python3 >/dev/null 2>&1 || {
  echo "ERROR: python3 is required." >&2
  exit 1
}

chmod +x "$cli_root/bin/agent-media" "$cli_root/install.sh"

mkdir -p "$HOME/.local/bin"
ln -sfn "$cli_root/bin/agent-media" "$HOME/.local/bin/agent-media"

config_dir="${AGENT_MEDIA_CONFIG_DIR:-${XDG_CONFIG_HOME:-$HOME/.config}/agent-media}"
data_dir="${AGENT_MEDIA_DATA_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/agent-media}"
mkdir -p "$config_dir" "$data_dir"
chmod 700 "$config_dir"

echo "ok.  agent-media -> $HOME/.local/bin/agent-media ($cli_root/bin/agent-media)"
echo "     config dir  : $config_dir (store keys in keys.env with chmod 600)"
echo "     spend ledger: $data_dir/ledger.jsonl"

if [[ "$register_office" == "1" ]] && command -v office >/dev/null 2>&1; then
  author_args=()
  if [[ -n "$by_author" ]]; then
    author_args=(--by "$by_author")
  fi
  if office tools add "${author_args[@]}" agent-media \
    --use "agent-media models; agent-media docs <model|capability>; agent-media <image|music|video|judge> ... --dry-run" \
    --note "Keys: --api-key-file, env GEMINI_API_KEY, or ~/.config/agent-media/keys.env (chmod 600). Monthly soft cap default \$40.00/mo in ~/.local/share/agent-media/ledger.jsonl. Always --dry-run first." \
    "Provider-agnostic, self-describing shared media CLI (image: gemini-nano-banana-3, music: lyria-4/3.5, video: gemini-omni-1.2-flash, judge: gemini-decision-1) with bundled docs and spend ledger" >/dev/null 2>&1; then
    echo "     office tools: registered 'agent-media'"
  else
    echo "!!  could not register 'agent-media' in Agent Office (is the office daemon running?)" >&2
  fi
fi

"$HOME/.local/bin/agent-media" --version
