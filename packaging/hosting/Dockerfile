# The MCP server over HTTP for the hosting (D24), from this checkout and its uv.lock.
FROM python:3.13-slim-trixie

WORKDIR /app
COPY pyproject.toml uv.lock README.md LICENSE NOTICE ./
COPY src src
COPY skills skills
RUN pip install --no-cache-dir uv==0.11.32 \
    && uv sync --frozen --no-dev --no-editable --no-cache \
    && useradd --system --no-create-home server

ENV PYTHONUNBUFFERED=1 XDG_CACHE_HOME=/data
EXPOSE 8080

# The volume belongs to root when it is new; the server itself does not run as root.
# FLY_APP_NAME is set by Fly.io.
CMD ["sh", "-c", "chown server: /data && exec setpriv --reuid=server --regid=server --init-groups /app/.venv/bin/deweloperuch-mcp --http --host 0.0.0.0 --port 8080 --allowed-host \"$FLY_APP_NAME.fly.dev\""]
