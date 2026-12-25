FROM python:3.13-slim
WORKDIR /app
ARG EXTRAS=""
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir ".${EXTRAS}" && useradd --system --uid 10001 app
USER app
# 0.0.0.0 is inside the container only; docker-compose publishes to 127.0.0.1.
ENV HOME_OPS_TRANSPORT=http HOME_OPS_HOST=0.0.0.0 HOME_OPS_PORT=8000
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"]
CMD ["home-ops-mcp"]
