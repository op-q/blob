# Blob API image for Fly.io (and any container host).
# Runs only the server; mobile/web/desktop clients are built elsewhere.
FROM python:3.12-slim

WORKDIR /app

# Install the server package first so source edits do not bust the dep layer.
COPY pyproject.toml setup.cfg ./
COPY server ./server
RUN pip install --no-cache-dir .

# Local SQLite lives on a mounted volume in production (see fly.toml);
# Supabase/Postgres is the durable store where configured.
RUN mkdir -p /data

ENV ASSISTANT_API_HOST=0.0.0.0 \
    ASSISTANT_API_PORT=8080 \
    ASSISTANT_DB_PATH=/data/assistant.sqlite3

EXPOSE 8080

CMD ["python3", "-m", "server.assistant_api.http"]
