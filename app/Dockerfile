# app/Dockerfile

FROM python:3.13-slim

WORKDIR /app

ENV PGEOCODE_DATA_DIR=/app/pgeocode_cache

RUN apt-get update && apt-get install -y \
    build-essential \
    curl \
    git \
    cron \
    && rm -rf /var/lib/apt/lists/*

COPY . .

COPY ./dependencies/cached_pgeocodes/GB.txt ./pgeocode_cache

RUN pip3 install -r requirements.txt

COPY crontab.txt /etc/cron.d/python_jobs
RUN chmod 0644 /etc/cron.d/python_jobs && \
    crontab /etc/cron.d/python_jobs

EXPOSE 8501

HEALTHCHECK CMD curl --fail http://localhost:8501/_stcore/health

ENTRYPOINT ["sh", "/app/entrypoint.sh"]
