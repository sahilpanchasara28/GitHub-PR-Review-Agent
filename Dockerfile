FROM python:3.12-slim

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md ./
COPY review_core ./review_core
COPY app ./app
COPY mcp_server ./mcp_server

RUN pip install --no-cache-dir .

# Optional: install semgrep for richer static analysis (larger image)
# RUN pip install --no-cache-dir semgrep

ENV PYTHONUNBUFFERED=1

# Render (and others) set PORT at runtime; default 8000 for local `docker run`.
EXPOSE 8000

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
