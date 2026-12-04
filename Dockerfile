FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOST=0.0.0.0 \
    PORT=8080 \
    NO_BROWSER=1 \
    PORTAL_MAX_JOBS=200 \
    PORTAL_BATAS_PER_MENIT=30

WORKDIR /app

# Node.js (>= 20) untuk skill data-emiten (tab Emiten IDX / POST /api/emiten).
RUN apt-get update \
    && apt-get install -y --no-install-recommends nodejs npm \
    && rm -rf /var/lib/apt/lists/* \
    && node -e "if (+process.versions.node.split('.')[0] < 20) process.exit(1)"

COPY requirements.txt requirements-optional.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-optional.txt

COPY skills/data-emiten/scripts/package.json ./skills/data-emiten/scripts/
RUN cd skills/data-emiten/scripts && npm install --omit=dev --no-audit --no-fund

COPY skills ./skills
COPY sample-data ./sample-data
COPY tools ./tools
COPY SOUL.md README.md LICENSE ./

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8080\")}/healthz', timeout=4)"

CMD ["python", "tools/portal_peserta.py"]
