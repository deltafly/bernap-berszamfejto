# ─────────────────────────────────────────────────────────────
#  Bérszámfejtő SaaS — API (FastAPI) Dockerfile
# ─────────────────────────────────────────────────────────────
FROM python:3.12-slim AS base

# WeasyPrint rendszerszintű függőségek (fontok, Cairo, Pango)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libcairo2 \
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    libgdk-pixbuf-2.0-0 \
    libffi-dev \
    libssl-dev \
    fonts-dejavu \
    fonts-liberation \
    fontconfig \
    curl \
 && rm -rf /var/lib/apt/lists/* \
 && fc-cache -fv

# IBM Plex Sans és JetBrains Mono fontok telepítése (a PDF-ek ezeket használják)
RUN mkdir -p /usr/share/fonts/truetype/ibm-plex \
 && curl -L https://github.com/IBM/plex/releases/download/v6.4.0/TrueType.zip \
      -o /tmp/plex.zip \
 && cd /tmp && unzip -q plex.zip || true \
 && find /tmp -name "*.ttf" -path "*IBM-Plex-Sans*" -exec cp {} /usr/share/fonts/truetype/ibm-plex/ \; \
 && rm -rf /tmp/plex.zip /tmp/TrueType \
 && fc-cache -fv \
 && apt-get remove -y curl unzip 2>/dev/null || true

WORKDIR /app

# Először csak requirements (cache-előny)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Forráskód
COPY src/ ./src/

# Nem-root user (security)
RUN useradd -m -u 1000 berszoft && chown -R berszoft:berszoft /app
USER berszoft

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app/src

EXPOSE 8000

# Healthcheck
HEALTHCHECK --interval=30s --timeout=10s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/healthz').read()"

CMD ["uvicorn", "payroll_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
