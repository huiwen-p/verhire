FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
WORKDIR /app

RUN useradd --create-home --uid 10001 sandbox
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir .

USER sandbox
EXPOSE 8002
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8002/health')"
CMD ["uvicorn", "doc_sandbox.main:app", "--host", "0.0.0.0", "--port", "8002"]
