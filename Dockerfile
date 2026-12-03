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
USER 10001:10001
EXPOSE 8000
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000", "--noreload"]
