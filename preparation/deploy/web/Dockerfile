FROM node:26-alpine AS build

WORKDIR /app
COPY elp-web/package.json elp-web/package-lock.json elp-web/.npmrc ./
RUN npm ci
COPY elp-web/ ./
RUN npm run type-check
RUN npm run build

FROM nginx:1.28-alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY preparation/deploy/nginx/nginx.conf /etc/nginx/nginx.conf
