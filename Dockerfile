FROM python:3.11-slim-bookworm

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DO_NOT_TRACK=1 \
    PREFECT_SERVER_ANALYTICS_ENABLED=false

COPY requirements-warehouse.txt requirements-platform.txt ./
RUN python -m pip install --no-cache-dir -r requirements-platform.txt

COPY freight/ freight/
COPY sql/ sql/

CMD ["python", "-m", "freight.pipeline"]

COPY dashboard/ dashboard/
