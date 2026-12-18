FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY packages/strelton /app/packages/strelton

RUN pip install --no-cache-dir /app/packages/strelton \
    && useradd --system --uid 10001 --home-dir /app strelton \
    && mkdir -p /data \
    && chown -R strelton:strelton /data /app

USER strelton

VOLUME ["/data"]
EXPOSE 8080

ENTRYPOINT ["strelton", "cloud", "serve", "--host", "0.0.0.0", "--port", "8080", "--storage", "/data/strelton-cloud.db"]
