FROM docker:28-cli@sha256:625d9431a9f54c5a2bc90f24f0e1c3d55b1349fd857dd85035f98c2c9acbdd4d AS engine
FROM python:3.13-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
WORKDIR /app
COPY --from=engine /usr/local/bin/docker /usr/local/bin/docker
COPY backend/requirements.txt backend/requirements.lock.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements.lock.txt && pip check
COPY backend/ ./
USER 10001:10001
ENTRYPOINT ["python", "manage.py", "render_gateway"]
