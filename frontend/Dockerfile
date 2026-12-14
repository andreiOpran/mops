# Production image: the built web app, served by Caddy (see deploy/).
# Local development does not use it: docker-compose.yml runs the Vite dev server.
FROM node:24-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM caddy:2-alpine
COPY --from=build /app/dist /srv
