#!/usr/bin/env bash
# Build one multi-architecture image (linux/arm64 for the Mac, linux/amd64 for GCP) from a clean
# commit, from the same Dockerfile and uv.lock, and push it to Artifact Registry.
source "$(dirname "$0")/_common.sh" "$@"
ROOT="$(cd "$HERE/../.." && pwd)"
# Check for Docker before creating anything, so a missing Docker stops the script with a clear message.
if ! command -v docker >/dev/null 2>&1 || ! docker buildx version >/dev/null 2>&1; then
  MSG="Docker with buildx is needed to build the image. Install Docker Desktop (free for personal use), start it, then rerun."
  if [[ $APPLY -eq 1 ]]; then echo "$MSG" >&2; exit 1; else echo "[dry run] warning: $MSG"; fi
fi
if [[ $APPLY -eq 1 ]] && ! docker info >/dev/null 2>&1; then
  echo "Docker is installed but not running. Start Docker Desktop, then rerun." >&2; exit 1
fi
if [[ -n "$(git -C "$ROOT" status --porcelain --untracked-files=no)" ]]; then
  echo "Commit or stash your changes first: the image must match one commit." >&2; exit 1
fi
COMMIT="$(git -C "$ROOT" rev-parse HEAD)"
if gcloud artifacts repositories describe pts --location="$REGION" --project="$PROJECT_ID" >/dev/null 2>&1; then
  echo "[skip] Artifact Registry repository pts exists"
else
  run gcloud artifacts repositories create pts --repository-format=docker --location="$REGION" \
      --project="$PROJECT_ID" --labels="$LABELS"
fi
run gcloud auth configure-docker "${REGION}-docker.pkg.dev" --quiet
# Docker Desktop's default builder can't push a multi-arch image; use a docker-container builder.
docker buildx inspect pts >/dev/null 2>&1 || run docker buildx create --name pts --driver docker-container
run docker buildx build --builder pts --platform=linux/amd64,linux/arm64 --build-arg GIT_COMMIT="$COMMIT" \
    -t "$IMAGE" -t "${IMAGE%:*}:${COMMIT:0:12}" --push "$ROOT"
