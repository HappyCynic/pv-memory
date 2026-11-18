FROM python:3.12-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends git openssh-client \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
COPY schemas ./schemas
# Optional extras, comma-separated: fastembed adds a local embedding runtime (set PV_MEMORY_EMBEDDER to use it).
ARG PV_MEMORY_EXTRAS=""
RUN pip install --no-cache-dir ".${PV_MEMORY_EXTRAS:+[$PV_MEMORY_EXTRAS]}"
ENV PV_MEMORY_SCHEMAS=/app/schemas \
    PV_MEMORY_PORT=8080
EXPOSE 8080
USER 10001
CMD ["pv-memory", "serve"]
