FROM node:26-slim AS build

ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1

WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-fund --include=dev

COPY . .
ARG NEXT_PUBLIC_API_URL=https://api.opensanctions.org
ARG NEXT_PUBLIC_BUILD_TIME=static
RUN --mount=type=secret,id=api_token \
    API_TOKEN="$(cat /run/secrets/api_token)" \
    npm run build

FROM node:26-slim

LABEL org.opencontainers.image.title="EveryPolitician Site"
LABEL org.opencontainers.image.source=https://github.com/opensanctions/everypolitician

# CI sets BUILD_DATE to the current day, which busts the layer cache here so
# the daily rebuild picks up Debian security fixes even when the base image
# tag hasn't moved. Keep it directly above the upgrade.
ARG BUILD_DATE=static
RUN apt-get update && apt-get upgrade -y \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* \
    && rm -rf /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/corepack \
       /usr/local/bin/npm /usr/local/bin/npx /usr/local/bin/corepack

RUN useradd -u 10000 -s /bin/false app

ENV TZ="UTC"
ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1
ENV HOSTNAME=0.0.0.0
ENV PORT=3000

WORKDIR /app
COPY --from=build --chown=app:app /app/.next/standalone ./
COPY --from=build --chown=app:app /app/.next/static ./.next/static
COPY --from=build --chown=app:app /app/public ./public

USER app
EXPOSE 3000
CMD ["node", "server.js"]
