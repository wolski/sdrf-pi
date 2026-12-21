# syntax=docker/dockerfile:1
# The pi coding agent on top of bigbio's sdrf-skills image: sdrf-tools, parse_sdrf with its
# ontology cache, the SDRF spec and the skills under /opt/sdrf-skills, plus Node, pi and
# command-line tools for reading deposited result files.
#
# SDRF_SKILLS_IMAGE defaults to bigbio's published image (amd64 only). `sdrf-pi build`
# builds that image natively from the same commit on other platforms and passes it here.
ARG SDRF_SKILLS_IMAGE=ghcr.io/bigbio/sdrf-skills@sha256:5d3043b5d7acc3d6f67897c7cd4b85a0008643969702aea504e0d96ad38d1e16
ARG NODE_IMAGE=node:22-trixie-slim
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.13.14

FROM ${NODE_IMAGE} AS node
FROM ${UV_IMAGE} AS uv
FROM ${SDRF_SKILLS_IMAGE}

ARG PI_VERSION=1.8.0
ARG DUCKDB_VERSION=v2.0.1
ARG TARGETARCH

# Search and reading, archives, tables, SQLite (Proteome Discoverer .msf/.pdResult), XML (.mzid).
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ripgrep fd-find file tree less unzip 7zip zstd xz-utils miller sqlite3 libxml2-utils \
        libstdc++6 procps \
    && rm -rf /var/lib/apt/lists/* \
    && ln -s /usr/bin/fdfind /usr/local/bin/fd

# Node from the official image; pi needs Node >= 22.19.
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
    && npm install -g "@earendil-works/pi-coding-agent@${PI_VERSION}" \
    && npm cache clean --force

COPY --from=uv /uv /uvx /usr/local/bin/

RUN curl -fsSL -o /tmp/duckdb.tar.gz \
        "https://github.com/duckdb/duckdb/releases/download/${DUCKDB_VERSION}/duckdb-cli-linux-${TARGETARCH}.tar.gz" \
    && mkdir /tmp/duckdb && tar -xzf /tmp/duckdb.tar.gz -C /tmp/duckdb \
    && find /tmp/duckdb -name duckdb -type f -exec install -m 755 {} /usr/local/bin/duckdb \; \
    && rm -rf /tmp/duckdb /tmp/duckdb.tar.gz \
    && duckdb --version

RUN pip install polars pyarrow openpyxl

# Unattended: the skills never ask questions. PI_OFFLINE stops pi's startup update checks only;
# model calls still go to the configured endpoints.
ENV SDRF_UNATTENDED=1 \
    PI_OFFLINE=1

RUN pi --version && sdrf-tools doctor && rg --version && fd --version && mlr --version && sqlite3 --version

COPY src/sdrf_pi/evidence-review.md /opt/sdrf-skills/skills/sdrf-pi-evidence-review.md
COPY --chmod=755 src/sdrf_pi/sdrf_checks.py /opt/sdrf-pi/sdrf_checks.py
RUN printf '#!/bin/sh\nexec python /opt/sdrf-pi/sdrf_checks.py "$@"\n' > /usr/local/bin/sdrf-review-checks \
    && chmod 755 /usr/local/bin/sdrf-review-checks
COPY skills/sdrf-skills-local.patch /tmp/sdrf-skills-local.patch
RUN git -C /opt/sdrf-skills apply /tmp/sdrf-skills-local.patch \
    && rm /tmp/sdrf-skills-local.patch

WORKDIR /job
CMD ["pi", "--help"]
