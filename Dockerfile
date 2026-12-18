FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DEBIAN_FRONTEND=noninteractive

# A real PostgreSQL server next to the app (free, from the Debian archive).
# gcc is needed by the test dependencies that have no aarch64 wheel on Python 3.8.
RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql postgresql-client libpq5 gcc libc6-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY . .
RUN pip install --no-cache-dir -r requirements.txt

EXPOSE 8000
CMD ["sh", "scripts/start.sh"]
