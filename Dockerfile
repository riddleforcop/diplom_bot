# Description:
# Dockerfile for deployment environment don't use for development
# Based on ubuntu 22.04 lts image

FROM pypy:3.11-slim
LABEL authors="xExnderxMxanx"

ENV TZ=Europe/Moscow
ENV SSL_VERIFY=false
ENV REQUEST_TIMEOUT=30
ENV MAX_RETRIES=3
RUN ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone

RUN apt-get update && apt-get install -y \
    gcc \
    libc-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY ./pyproject.toml /app/

RUN pypy3.11 -m ensurepip
RUN pypy3.11 -m pip install --upgrade pip
RUN pypy3.11 -m pip install poetry

RUN poetry config virtualenvs.create false
RUN poetry config cache-dir /tmp/cache
RUN poetry install --no-interaction --no-ansi --no-root

WORKDIR /app/tgbot

CMD ["pypy3.11", "."]
