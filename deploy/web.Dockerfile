# syntax=docker/dockerfile:1
# Emma's web app, built, and the small job that publishes it: `docker compose up web` copies the
# build into the `web-dist` volume Caddy serves, then exits (deploy/web-publish.sh). No service
# restarts for it, so a change of the web app reaches learners without anyone being cut off.
# What it is made of: deploy/web.Dockerfile.dockerignore.

FROM node:22-bookworm-slim AS build
RUN npm install -g pnpm@10
WORKDIR /app/web
COPY web/package.json web/pnpm-lock.yaml ./
# postinstall (copy-vendor.mjs) downloads Live2D, mediapipe and the classroom into public/
COPY web/scripts ./scripts
RUN pnpm install --frozen-lockfile
COPY web/ ./
RUN pnpm build

FROM busybox:1.37
COPY --from=build /app/web/dist /dist
COPY deploy/web-publish.sh /web-publish.sh
RUN sed -i 's/\r$//' /web-publish.sh && chmod +x /web-publish.sh
CMD ["/web-publish.sh"]
