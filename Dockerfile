FROM python:3.13-slim

RUN useradd --create-home --uid 10001 lotse && mkdir /data && chown lotse /data
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir .

USER lotse
ENV BL_DATA_DIR=/data BL_HOST=0.0.0.0 BL_PORT=8484 PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8484
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8484/login', timeout=3)"
CMD ["bewerbungslotse", "serve"]
