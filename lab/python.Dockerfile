# Image for the Python demo services (order-service, inventory-service). Build context: lab/
# Base images come from infra/versions.env via compose build args (never `latest`).
ARG PYTHON_BASE_IMAGE
ARG UV_IMAGE

FROM ${UV_IMAGE} AS uv

FROM ${PYTHON_BASE_IMAGE}
ARG SERVICE
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    PYTHONUNBUFFERED=1
COPY --from=uv /uv /usr/local/bin/uv

WORKDIR /src
# The whole workspace is small; uv needs every member's pyproject to resolve the frozen lock.
COPY pyproject.toml uv.lock .python-version ./
COPY pycommon ./pycommon
COPY order-service ./order-service
COPY inventory-service ./inventory-service
RUN uv sync --frozen --no-dev --no-editable --package "${SERVICE}" \
    && useradd --system --uid 10001 --no-create-home app

USER 10001
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
    CMD ["/app/.venv/bin/python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=2)"]
# APP_MODULE is set per service in compose (e.g. order_service.main:app).
CMD ["sh", "-c", "exec /app/.venv/bin/uvicorn \"$APP_MODULE\" --host 0.0.0.0 --port 8000 --no-access-log"]
