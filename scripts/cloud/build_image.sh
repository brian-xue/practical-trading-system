#!/usr/bin/env bash
# Build one multi-architecture image (linux/arm64 for the Mac, linux/amd64 for GCP) from a clean
# commit, from the same Dockerfile and uv.lock, and push it to Artifact Registry.
source "$(dirname "$0")/_common.sh" "$@"
ROOT="$(cd "$HERE/../.." && pwd)"
if [[ -n "$(git -C "$ROOT" status --porcelain --untracked-files=no)" ]]; then
  echo "Commit or stash your changes first: the image must match one commit." >&2; exit 1
fi
COMMIT="$(git -C "$ROOT" rev-parse HEAD)"
run gcloud artifacts repositories create pts --repository-format=docker --location="$REGION" \
    --project="$PROJECT_ID" --labels="$LABELS" || true
run gcloud auth configure-docker "${REGION}-docker.pkg.dev" --quiet
run docker buildx build --platform=linux/amd64,linux/arm64 --build-arg GIT_COMMIT="$COMMIT" \
    -t "$IMAGE" -t "${IMAGE%:*}:${COMMIT:0:12}" --push "$ROOT"
