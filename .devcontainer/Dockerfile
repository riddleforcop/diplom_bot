# Description:
# Dockerfile for development environment don't use for production
# Based on ubuntu 22.04 lts image

FROM ubuntu:22.04

# Install python3. pip, redis, vim, zsh, zsh-autosuggestions, zsh-syntax-highlighting, sshd, sudo
RUN apt-get update && \
    apt-get install -y build-essential autoconf automake git \
    redis-server vim wget \
    openssh-server \
    sudo \
    zsh zsh-autosuggestions zsh-syntax-highlighting && \
    apt-get clean

# Set timezone for support python pytz
ENV TZ=Europe/Moscow
RUN export TZ=Europe/Moscow && \
    ln -snf /usr/share/zoneinfo/$(TZ) /etc/localtime && echo $(TZ) > /etc/timezone

# Create user and group and home directory
RUN groupadd -r app && useradd -r -g app -m -d /app app

# add app user to sudo group
RUN usermod -aG sudo app

# Set password for app user
RUN echo 'app:app' | chpasswd

WORKDIR /app
COPY .env /app/.env
COPY .devcontainer/zshrc /app/.zshrc

COPY .devcontainer/start.sh /app/start.sh
RUN chmod +x /app/start.sh

# Set default shell
RUN chsh -s /bin/zsh app

# Get redis password from .env file
RUN REDIS_PASSWORD=$(grep REDIS_PASSWORD /app/.env | cut -d '=' -f2) && \
    echo "requirepass $REDIS_PASSWORD" >> /etc/redis/redis.conf \
    && echo "masterauth $REDIS_PASSWORD" >> /etc/redis/redis.conf

# Set redis password for redis-cli
RUN echo "export REDISCLI_AUTH=$(grep REDIS_PASSWORD /app/.env | cut -d '=' -f2)" >> /app/.zshrc

# Download python3.11 source code and build and install to /app/python3.11
RUN wget https://downloads.python.org/pypy/pypy3.11-v7.3.19-linux64.tar.bz2 && \
    tar -xvf pypy3.11-v7.3.19-linux64.tar.bz2 && \
    rm pypy3.11-v7.3.19-linux64.tar.bz2 && \
    mv pypy3.11-v7.3.19-linux64 /opt/pypy3.11

# Set user and group for /app directory
RUN chown -R app:app /app

ENV PATH="/opt/pypy3.11/bin:$PATH"

RUN rm /app/.env

EXPOSE 22
EXPOSE 6379

RUN apt-get autoremove -y && \
    apt-get autoclean -y && \
    rm -rf /var/lib/apt/lists/* /tmp/* /var/tmp/*

USER app
ENV USER=app
ENV HOME=/app

RUN exec /bin/zsh

# Install python3.11 pip
RUN /opt/pypy3.11/bin/python3.11 -m ensurepip && \
    /opt/pypy3.11/bin/python3.11 -m pip install --upgrade pip

WORKDIR /app/src

CMD ["/app/start.sh"]
