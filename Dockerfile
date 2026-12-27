# AXIOM in a container: API + UI on port 8000, data in the /data volume, OPA bundled for adapters_example/opa_adapter.py.
#   docker compose up --build        then open http://localhost:8000
# AXIOM has no user authentication. Publish the port on loopback or a trusted network only.

# ---- UI build (frontend/dist is also committed; rebuilding here keeps the image in step with frontend/src)
FROM node:22-alpine AS ui
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
COPY examples/ /examples/
RUN npx vite build

# ---- OPA binary (static build) for the OPA/Rego adapter
FROM openpolicyagent/opa:latest-static AS opa

# ---- runtime
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    AXIOM_BIND=0.0.0.0 AXIOM_PORT=8000 AXIOM_DB_PATH=/data/axiom.db AXIOM_REPORTS_DIR=/data/reports \
    OPA_PATH=/usr/local/bin/opa
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY --from=opa /opa /usr/local/bin/opa
COPY backend/ backend/
COPY contracts/ contracts/
COPY schemas/ schemas/
COPY conformance/ conformance/
COPY examples/ examples/
COPY benchmarks/ benchmarks/
COPY prompts/ prompts/
COPY adapters_example/*.py adapters_example/*.md adapters_example/
COPY scripts/ scripts/
COPY --from=ui /ui/dist frontend/dist
RUN useradd --create-home --uid 10001 axiom && mkdir -p /data && chown axiom /data
USER axiom
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=4).status == 200 else 1)"
WORKDIR /app/backend
CMD ["python", "-m", "axiom", "serve"]
