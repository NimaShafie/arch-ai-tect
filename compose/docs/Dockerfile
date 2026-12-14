# compose/docs/Dockerfile

FROM python:3.13-slim-bookworm

# System deps for building Python packages & using git/curl.
# apt-get upgrade pulls the latest security patches for the base OS packages.
RUN apt-get update && \
    apt-get upgrade -y && \
    apt-get install -y --no-install-recommends \
        build-essential \
        git \
        curl \
        ca-certificates && \
    rm -rf /var/lib/apt/lists/*

# Everything in the container will live under /work
WORKDIR /work

# Copy the requirements files needed for install
# Build context is repo root (.. in docker-compose.yml)
COPY requirements.txt ./requirements.txt
COPY server/requirements.txt ./server/requirements.txt
COPY docs/requirements.txt ./docs/requirements.txt

# Install your project deps (this brings in sqlmodel etc.)
RUN pip install --no-cache-dir -r requirements.txt

# Install MkDocs + plugins
RUN pip install --no-cache-dir \
      mkdocs \
      mkdocs-material \
      mkdocs-material-extensions \
      mkdocs-macros-plugin \
      mkdocs-exclude \
      mkdocs-monorepo-plugin \
      mkdocs-awesome-pages-plugin

# MkDocs + Python cache locations
ENV XDG_CACHE_HOME=/var/mkdocs/cache
ENV PYTHONPATH=/work
