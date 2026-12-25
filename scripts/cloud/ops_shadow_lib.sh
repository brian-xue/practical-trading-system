#!/bin/bash
# Shared by the shadow run, backup and restore scripts on the ops VM. Sourced, not run.
# Paths and tools can be overridden for an offline rehearsal (tests/test_ops_backup.py):
#   PTS_ETC   config directory           (default /etc/pts)
#   PTS_ROOT  working directory          (default /var/pts; state is $PTS_ROOT/state)
#   PTS_BACKUP_URL  gs://... or, for rehearsals only, a local directory
#   PTS_PY    command that runs scripts/ops_run.py with host paths (default: the pinned image)
ETC="${PTS_ETC:-/etc/pts}"
ROOT="${PTS_ROOT:-/var/pts}"
# shellcheck disable=SC1091
source "$ETC/config.env"
# shellcheck disable=SC1091
source "$ETC/shadow.env"
S="$ROOT/state"
REMOTE="${PTS_BACKUP_URL:-gs://$BUCKET/ops/shadow}"

py() {
  if [[ -n "${PTS_PY:-}" ]]; then
    # shellcheck disable=SC2086
    $PTS_PY "$@"
  else
    # /var/pts is mounted at the same path, so host paths work inside the container.
    docker run --rm -v "$ROOT":"$ROOT" "$SHADOW_IMAGE" python scripts/ops_run.py "$@"
  fi
}

host_alert() {  # an alert raised outside the container still reaches the PTS_ALERT policy
  echo "PTS_ALERT $*" >&2
  if [[ -z "${PTS_PY:-}" ]]; then
    gcloud logging write pts-shadow-host "PTS_ALERT $*" --severity=ERROR >/dev/null 2>&1 \
      || logger -t pts-shadow "PTS_ALERT $*"
  fi
}

remote_ls() {  # names of the entries directly under $REMOTE/$1 (no trailing slash)
  if [[ "$REMOTE" == gs://* ]]; then
    gcloud storage ls "$REMOTE/$1/" 2>/dev/null | sed -E 's#/$##; s#.*/##' || true
  else
    [[ -d "$REMOTE/$1" ]] && ls -1 "$REMOTE/$1" || true
  fi
}

remote_get() {  # remote_get SUBPATH LOCAL_DIR   (copies a file or a directory into LOCAL_DIR)
  mkdir -p "$2"
  if [[ "$REMOTE" == gs://* ]]; then
    gcloud storage cp -r -q "$REMOTE/$1" "$2/"
  else
    cp -r "$REMOTE/$1" "$2/"
  fi
}

remote_put_new() {  # remote_put_new LOCAL_DIR SUBPATH   (never replaces an existing object)
  if [[ "$REMOTE" == gs://* ]]; then
    gcloud storage cp -r --no-clobber -q "$1" "$REMOTE/$2"
  else
    mkdir -p "$(dirname "$REMOTE/$2")"
    [[ -e "$REMOTE/$2" ]] && { echo "refusing to replace $REMOTE/$2" >&2; return 1; }
    cp -r "$1" "$REMOTE/$2"
  fi
}
