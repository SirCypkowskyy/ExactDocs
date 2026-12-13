# The webhook dispatcher of the Cloud Run runners (docs/releasing/runners.md "Cloud Run runners").
# Standard library only.
FROM python:3.14-slim-trixie@sha256:f1b121a95d6295f7291a0fda8280f747efd657bd055e7c1f156936ed2dc5a112
RUN useradd --create-home dispatcher
# Cloud Run runs the image as this named user; nothing here checks a numeric UID (DL3066).
# hadolint ignore=DL3066
USER dispatcher
WORKDIR /app
COPY dispatcher.py .
CMD ["python", "-u", "dispatcher.py"]
