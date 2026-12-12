FROM mcr.microsoft.com/devcontainers/python:1.1.4-3.10-bookworm

USER root

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

WORKDIR /workspace

RUN rm -f /etc/apt/sources.list.d/yarn.list /etc/apt/sources.list.d/yarn.sources && apt-get update && apt-get install -y \
    git \
    curl \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /tmp/requirements.txt

RUN python -m pip install --no-cache-dir \
    setuptools==60.10.0 \
    wheel==0.45.1

RUN python -m pip install --no-cache-dir \
    --no-build-isolation \
    -r /tmp/requirements.txt

RUN python -m pip install --no-cache-dir \
    pytest \
    ruff \
    httpx

EXPOSE 8000
EXPOSE 5173

USER vscode

CMD ["sleep", "infinity"]

RUN python -m pip install --no-cache-dir --upgrade pip setuptools wheel

RUN python -m pip install --no-cache-dir -r /tmp/requirements.txt
