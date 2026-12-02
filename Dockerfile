# Build Vue once, then serve it together with the Python API.
FROM node:24-bookworm-slim AS frontend
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json frontend/.npmrc ./
RUN npm ci --ignore-scripts
COPY frontend/ ./
RUN npm run build

FROM node:24-bookworm-slim AS payment
WORKDIR /build/opcpay
COPY backend/opcpay/package*.json ./
RUN npm ci --omit=dev --ignore-scripts

FROM python:3.13-slim-bookworm AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=10000
WORKDIR /app
COPY backend/requirements.lock.txt ./backend/requirements.lock.txt
RUN pip install --no-cache-dir -r backend/requirements.lock.txt
COPY backend/ ./backend/
COPY --from=payment /usr/local/bin/node /usr/local/bin/node
COPY --from=payment /build/opcpay/node_modules ./backend/opcpay/node_modules
COPY --from=frontend /build/frontend/dist ./frontend/dist
EXPOSE 10000
# One worker: current sessions and import rate limits are process-local.
CMD ["sh", "-c", "exec uvicorn backend.app:app --host 0.0.0.0 --port ${PORT:-10000} --workers 1 --proxy-headers --forwarded-allow-ips='*'"]
