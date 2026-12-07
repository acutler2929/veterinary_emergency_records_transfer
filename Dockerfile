FROM node:24-bookworm-slim AS frontend
WORKDIR /app/frontend
RUN npm install --global pnpm@11.28.7
COPY frontend/package.json frontend/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend/ ./
RUN pnpm build

FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY manage.py ./
COPY apps/ apps/
COPY scripts/ scripts/
COPY templates/ templates/
COPY vert/ vert/
COPY --from=frontend /app/apps/vert_core/dist/ apps/vert_core/dist/
# Pet photos (ADR-0048): the folder belongs to the app user, so the Docker volume mounted here is writable.
RUN mkdir -p /app/media && chown 10001:10001 /app/media
USER 10001:10001
EXPOSE 8000
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000", "--noreload"]
