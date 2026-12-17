# Imagem do Auto_work (API + painel + robô). O navegador roda sem janela (headless) dentro do
# contêiner: para LinkedIn/Indeed com login, CAPTCHA e o modo revisão com a janela visível, prefira a
# instalação local (install.sh).
#   docker compose up -d   ->  http://127.0.0.1:8765

FROM node:22-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN OUT_DIR=/app/dist npm run build

FROM python:3.12-slim
ARG VERSION=""
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    AUTOWORK_HOME=/data \
    AUTOWORK_HEADLESS=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
WORKDIR /app
COPY pyproject.toml README.md ./
COPY autowork ./autowork
COPY --from=frontend /app/dist ./autowork/web/dist
# libatomic1: o Node que vem dentro do Playwright precisa dela e a imagem slim não traz.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libatomic1 \
    && if [ -n "$VERSION" ]; then sed -i "s/^version = \".*\"/version = \"${VERSION}\"/" pyproject.toml; fi \
    && pip install . \
    && python -m playwright install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/* /root/.cache
VOLUME ["/data"]
EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request as u; u.urlopen(u.Request('http://127.0.0.1:8765/api/status', headers={'Host': 'localhost'}), timeout=4)"
CMD ["autowork", "painel", "--host", "0.0.0.0", "--porta", "8765", "--no-abrir"]
