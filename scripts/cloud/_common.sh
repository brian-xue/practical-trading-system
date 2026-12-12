# Shared helpers. Every script is a dry run unless --apply is passed.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [[ ! -f "$HERE/config.env" ]]; then
  echo "Missing scripts/cloud/config.env (copy config.env.example and fill it in)." >&2; exit 1
fi
# shellcheck disable=SC1091
source "$HERE/config.env"
APPLY=0
for a in "$@"; do [[ "$a" == "--apply" ]] && APPLY=1; done
LABELS="app=pts"
run() {
  if [[ $APPLY -eq 1 ]]; then echo "+ $*"; "$@"; else echo "[dry run] $*"; fi
}
[[ $APPLY -eq 1 ]] || echo "Dry run: nothing will be created or changed. Add --apply to run."
