# Só o front-end (nginx), conversando com a imagem do backend pelo /api.
FROM node:22-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
ARG VERSION=""
RUN if [ -n "$VERSION" ]; then npm version --no-git-tag-version --allow-same-version "$VERSION"; fi \
    && OUT_DIR=dist npm run build

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
