# Build the React app, then serve it with nginx (which also forwards /api to the backend).
# The build context is ./frontend (see docker-compose.yml) because the dashboard imports the
# shared chat from ../chat.
FROM node:22-alpine AS build
WORKDIR /app
COPY chat ./chat
WORKDIR /app/dashboard
COPY dashboard/package.json dashboard/package-lock.json* ./
# With a lockfile (recommended: run `npm install` once and commit package-lock.json) use `npm ci`.
RUN if [ -f package-lock.json ]; then npm ci --no-audit --no-fund; else npm install --no-audit --no-fund; fi
COPY dashboard/ ./
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.27-alpine
COPY dashboard/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dashboard/dist /usr/share/nginx/html
EXPOSE 8080
