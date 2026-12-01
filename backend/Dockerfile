FROM python:3.13-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
WORKDIR /app
COPY requirements.txt requirements.lock.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements.lock.txt && pip check
COPY . .
RUN useradd --system --uid 10001 appuser
USER appuser
CMD ["python","manage.py","runserver","0.0.0.0:8000"]
