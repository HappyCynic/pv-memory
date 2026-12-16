FROM mcr.microsoft.com/devcontainers/python:1-3.13-bookworm
# uv from its official image; pin a tested version when upgrading.
COPY --from=ghcr.io/astral-sh/uv:0.8 /uv /uvx /usr/local/bin/
# The base image ships a Yarn apt source whose signing key has rotated, which makes every
# apt-get update fail. pv-memory does not use Yarn, so drop the source before updating.
RUN rm -f /etc/apt/sources.list.d/yarn.list \
 && apt-get update \
 && apt-get install -y --no-install-recommends sqlite3 openssh-client \
 && rm -rf /var/lib/apt/lists/*
