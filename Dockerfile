FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOST=0.0.0.0 \
    PORT=8765 \
    LOG_FORMAT=json

WORKDIR /app

# Non-root user for production container isolation
RUN useradd --create-home --shell /usr/sbin/nologin appuser

COPY --chown=appuser:appuser . /app

USER appuser

EXPOSE 8765

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request, sys; r = urllib.request.urlopen('http://127.0.0.1:8765/healthz', timeout=3); sys.exit(0 if r.status == 200 else 1)"

CMD ["python", "-m", "api.server"]
