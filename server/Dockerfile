FROM python:3.13-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 NUMBA_CACHE_DIR=/tmp/numba
RUN apt-get update && apt-get install -y --no-install-recommends libglib2.0-0 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY bnogram ./bnogram
COPY models ./models
RUN useradd --system --uid 10001 bn && mkdir -p /srv/bnogram && chown bn /srv/bnogram
USER bn
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/healthz')"
# One process; photos are measured on worker threads (BN_ANALYSIS_WORKERS). Run it behind an https proxy and set
# FORWARDED_ALLOW_IPS to that proxy's address only, or anyone could fake their IP and dodge the login limits.
CMD ["uvicorn", "bnogram.api.app:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
