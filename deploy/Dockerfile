FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
RUN apt-get update \
 && apt-get install -y --no-install-recommends git openssh-client \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml README.md LICENSE NOTICE ./
COPY src ./src
COPY schemas ./schemas
# Optional extras, comma-separated: fastembed adds a local embedding runtime (set PV_MEMORY_EMBEDDER to use it).
ARG PV_MEMORY_EXTRAS=""
RUN pip install --no-cache-dir ".${PV_MEMORY_EXTRAS:+[$PV_MEMORY_EXTRAS]}"
ENV PV_MEMORY_SCHEMAS=/app/schemas \
    PV_MEMORY_PORT=8080
# The runtime user, with a passwd entry: ssh (git and encrypted remotes) refuses to run for a uid it can't look
# up. Its home is the data volume's mount point, owned by it so a new named volume starts writable.
RUN groupadd --gid 10001 pv-memory \
 && useradd --uid 10001 --gid 10001 --home-dir /data --no-create-home --shell /usr/sbin/nologin pv-memory \
 && mkdir -p /data && chown 10001:10001 /data
EXPOSE 8080
USER 10001
CMD ["pv-memory", "serve"]
