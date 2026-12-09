FROM node:22-alpine AS frontend
WORKDIR /app
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ .
RUN npm run build
FROM nginx:1.27-alpine
COPY --from=frontend /app/dist /usr/share/nginx/html
