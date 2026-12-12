#!/usr/bin/env bash
# Build the container and push it to Artifact Registry in the project (needed before Spot jobs).
source "$(dirname "$0")/_common.sh" "$@"
ROOT="$(cd "$HERE/../.." && pwd)"
if [[ -n "$(git -C "$ROOT" status --porcelain --untracked-files=no)" ]]; then
  echo "Commit or stash your changes first: the image must match one commit." >&2; exit 1
fi
COMMIT="$(git -C "$ROOT" rev-parse HEAD)"
run gcloud artifacts repositories create pts --repository-format=docker --location="$REGION" \
    --project="$PROJECT_ID" --labels="$LABELS"
run gcloud auth configure-docker "${REGION}-docker.pkg.dev" --quiet
run docker build --platform=linux/amd64 --build-arg GIT_COMMIT="$COMMIT" \
    -t "$IMAGE" -t "${IMAGE%:*}:${COMMIT:0:12}" "$ROOT"
run docker push --all-tags "${IMAGE%:*}"
