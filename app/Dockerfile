# The image of an Asocio instance. The same image for every association;
# differences come from environment variables (see ARCHITECTURE.md at the repository root).
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
RUN useradd --create-home --uid 1000 asocio \
 && mkdir -p /data/media && chown -R asocio /data

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY --chown=asocio . .
RUN SECRET_KEY=build python manage.py collectstatic --noinput

# Which build this is, shown in problem reports (last, so it does not invalidate the cached layers).
ARG ASOCIO_VERSION=dev
ENV ASOCIO_VERSION=$ASOCIO_VERSION

USER asocio
EXPOSE 8000
ENV MEDIA_ROOT=/data/media
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=4).status==200 else 1)"
ENTRYPOINT ["./entrypoint.sh"]
CMD ["gunicorn", "asocio.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "2", "--threads", "2", "--max-requests", "1000", "--max-requests-jitter", "100", "--access-logfile", "-"]
