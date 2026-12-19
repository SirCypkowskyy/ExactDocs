# The webhook dispatcher of the Cloud Run runners (docs/releasing/runners.md "Cloud Run runners").
# Standard library only.
FROM python:3.15-slim-trixie@sha256:b70a7fb3e60ceaf202ec9643be7d05cfddd334840ec58c54cda64242d743e41d
RUN useradd --create-home dispatcher
# Cloud Run runs the image as this named user; nothing here checks a numeric UID (DL3066).
# hadolint ignore=DL3066
USER dispatcher
WORKDIR /app
COPY dispatcher.py .
CMD ["python", "-u", "dispatcher.py"]
