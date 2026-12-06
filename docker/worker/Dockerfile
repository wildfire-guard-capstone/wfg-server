ARG ELMFIRE_BASE=ghcr.io/wildfire-guard-capstone/elmfire-base:latest
FROM ${ELMFIRE_BASE}

WORKDIR /app
COPY pyproject.toml README.md ./
COPY app ./app
COPY spread ./spread

RUN pip install --no-cache-dir --no-deps . && \
    pip install --no-cache-dir "pydantic>=2.7" "pydantic-settings>=2.3"

ENV PYTHONUNBUFFERED=1
ENTRYPOINT ["bash"]
