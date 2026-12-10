# syntax=docker/dockerfile:1.7
# South Sound Massage — reusable local development environment.
# Mount the existing repository at /workspace; no starter files are injected.
FROM node:24-bookworm-slim AS node_runtime
FROM python:3.10-bookworm AS development

COPY --from=node_runtime /usr/local/bin/node /usr/local/bin/node
COPY --from=node_runtime /usr/local/lib/node_modules /usr/local/lib/node_modules

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    NPM_CONFIG_CACHE=/home/vscode/.npm

RUN ln -s /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -s /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
    && apt-get update \
    && apt-get install -y --no-install-recommends git curl ca-certificates sudo build-essential pkg-config libpq-dev \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 1000 vscode \
    && useradd --uid 1000 --gid vscode --create-home --shell /bin/bash vscode \
    && echo 'vscode ALL=(root) NOPASSWD:ALL' > /etc/sudoers.d/vscode \
    && chmod 0440 /etc/sudoers.d/vscode \
    && mkdir -p /workspace /home/vscode/.npm

# General-purpose development tools; application versions come from the repo.
RUN python -m pip install --no-cache-dir pytest ruff httpx \
    && chown -R vscode:vscode /workspace /home/vscode/.npm

COPY shop/requirements.txt /tmp/requirements.txt

RUN python -m pip install --no-cache-dir setuptools==60.10.0 wheel==0.45.1
RUN python -m pip install --no-cache-dir --no-build-isolation -r /tmp/requirements.txt

WORKDIR /workspace
USER vscode
EXPOSE 8000 5173
CMD ["bash"]
