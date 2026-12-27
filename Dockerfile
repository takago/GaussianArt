# Independent CPU-only service. Build recipe; no catalogue source or volume.
FROM python:3.12-slim AS build
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential cmake ninja-build git libzstd-dev ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /src
COPY requirements-spz.txt pyproject.toml README.md ./
COPY gaussianart ./gaussianart
RUN python -m venv /opt/venv && /opt/venv/bin/pip install --no-cache-dir '.[service]' -r requirements-spz.txt && /opt/venv/bin/pip check

FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libzstd1 libstdc++6 ca-certificates fonts-dejavu-core fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd -g 10001 art && useradd -r -u 10001 -g art -d /tmp art
COPY --from=build /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
EXPOSE 8103
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8103/health', timeout=3).close()"]
CMD ["gaussianart-serve", "--host", "0.0.0.0", "--port", "8103"]
