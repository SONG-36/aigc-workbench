FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/backend/src
WORKDIR /app
COPY backend/requirements-runtime.lock backend/requirements-runtime.lock
RUN python -m pip install --no-cache-dir --only-binary=:all: -r backend/requirements-runtime.lock \
    && python -m pip check
COPY backend/src backend/src
COPY docs docs
COPY frontend/dist frontend/dist
COPY release.json release.json
COPY deploy/ubuntu/init_runtime.py deploy/ubuntu/init_runtime.py
# Verified bundles may be extracted with a private umask on the host. These
# allowlisted image files contain no credentials and must be readable by UID 1000.
RUN chmod -R a+rX backend/src docs frontend/dist release.json deploy/ubuntu
USER 1000:1000
CMD ["python", "-m", "aigc_workbench.pilot_server", "--config", "/srv/aigc/pilot.json"]
