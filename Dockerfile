# One image for the Mac, GCP and any VPS. Data, runs and secrets are mounted, never baked in.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /uvx /bin/

WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-install-project --extra dev
COPY src ./src
COPY scripts ./scripts
COPY configs ./configs
COPY tests ./tests
# The ledger's history travels with the image so trial numbers keep counting up.
COPY ledger ./ledger
COPY reports ./reports
RUN uv sync --frozen --extra dev
ENV PATH="/opt/venv/bin:$PATH"
# Built only from a clean commit (scripts/cloud/build_image.sh); the ledger records it.
ARG GIT_COMMIT=unknown
ENV PTS_GIT_COMMIT=$GIT_COMMIT

# data/ and runs/ are mounted from the host or synced from storage; ledger/ and reports/ are copied out.
CMD ["python", "-m", "pytest", "-q"]
