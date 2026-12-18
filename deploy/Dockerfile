FROM python:3.14-slim@sha256:03d49e06b761277805c529646a538515c22d7b1e2240fc62b704b0e027a2ae2e
RUN apt-get update \
 && apt-get install -y --no-install-recommends git openssh-client \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml README.md LICENSE NOTICE ./
COPY src ./src
COPY schemas ./schemas
# Optional extras, comma-separated: fastembed adds the local model runtime, for the cross-encoder canonicalizer (on by
# default once installed) and the fastembed embedder (set PV_MEMORY_EMBEDDER to use it). CI publishes this build as
# x.y.z-fastembed.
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
