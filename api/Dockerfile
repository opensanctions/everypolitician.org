ARG python_image=python:3.13-slim

# ------------------------------------------------------------------------
# Stage 1: Build and install dependencies
# ------------------------------------------------------------------------
FROM ${python_image} AS build

# pyicu, pulled in by normality, compiles against ICU.
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    pkg-config \
    locales \
    libicu-dev \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

RUN localedef -i en_US -c -f UTF-8 -A /usr/share/locale/locale.alias en_US.UTF-8

ENV PATH="/opt/venv/bin:$PATH"
COPY . /app
RUN python -m venv /opt/venv
RUN pip install --no-cache-dir /app

# ------------------------------------------------------------------------
# Stage 2: Export a final runtime image
# ------------------------------------------------------------------------
FROM ${python_image}

LABEL org.opencontainers.image.title="EveryPolitician cadre"
LABEL org.opencontainers.image.licenses="MIT"
LABEL org.opencontainers.image.source="https://github.com/opensanctions/everypolitician"

ENV LANG="en_US.UTF-8"
ENV TZ="UTC"
ENV PYTHONUNBUFFERED=1
ENV VIRTUAL_ENV=/opt/venv
ENV PATH="$VIRTUAL_ENV/bin:$PATH"
ENV CADRE_LOG_JSON=true

# The base image trails Debian's security updates; upgrade so the daily rebuild
# picks them up as soon as Debian ships them.
RUN apt-get update && apt-get upgrade -y \
    && apt-get install -y --no-install-recommends \
    libicu76 \
    ca-certificates \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

RUN useradd -u 10000 -s /bin/false app
USER app

# /app keeps alembic.ini and the migrations, so `alembic upgrade head` runs from here.
WORKDIR /app
COPY --from=build /opt/venv /opt/venv
COPY --from=build /app /app
COPY --from=build /usr/lib/locale/locale-archive /usr/lib/locale/locale-archive

CMD ["cadre", "serve"]
