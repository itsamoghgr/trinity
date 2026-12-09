FROM python:3.14-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /service

# Install the exact versions from uv.lock first, so this layer is reused until dependencies change.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
ENV PATH="/service/.venv/bin:$PATH"

COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app

# Run as an unprivileged user, never as root.
RUN useradd --system --no-create-home --shell /usr/sbin/nologin trinity
USER trinity

EXPOSE 8000
