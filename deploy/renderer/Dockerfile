# Build only from a committed source archive. No deployment secrets or database access.
FROM node:22-bookworm-slim@sha256:be979e5523c76fa4d5ca4ebd3099078f220aa47ec39c48ad5b5df9314debd6eb AS js
WORKDIR /app/apps/admin-web
COPY apps/admin-web/package.json apps/admin-web/package-lock.json ./
RUN npm ci --no-audit --no-fund

FROM python:3.13-slim-bookworm@sha256:f0fa218d5b06f9b9235024fa061cde2cb141f726de52134471053d2d9b5324a3
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/playwright PYTHONDONTWRITEBYTECODE=1 HOME=/tmp
WORKDIR /app
COPY --from=js /usr/local/bin/node /usr/local/bin/node
COPY --from=js /app/apps/admin-web/node_modules /app/apps/admin-web/node_modules
COPY backend/requirements.txt backend/requirements.lock.txt /app/backend/
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 libstdc++6 poppler-utils \
 && pip install --no-cache-dir -r backend/requirements.txt -r backend/requirements.lock.txt && pip check \
 && node apps/admin-web/node_modules/playwright/cli.js install --with-deps chromium \
 && rm -rf /var/lib/apt/lists/* && chmod -R a+rX /opt/playwright
COPY backend/editorial/__init__.py backend/editorial/snapshot_contract.py backend/editorial/bundle_contract.py backend/editorial/layout.py /app/backend/editorial/
COPY backend/export_magazine.py /app/backend/
COPY apps/admin-web/scripts/export-magazine.mjs /app/apps/admin-web/scripts/
USER 10001:10001
ENTRYPOINT ["python", "/app/backend/export_magazine.py"]
