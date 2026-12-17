FROM python:3.13-slim AS build
LABEL org.opencontainers.image.source="https://github.com/adamtheturtle/coderpad-cli"
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.13.0 /uv /bin/uv
WORKDIR /build
COPY . .
ARG CODERPAD_CLI_VERSION=0.0.0
RUN SETUPTOOLS_SCM_PRETEND_VERSION_FOR_CODERPAD_CLI=$CODERPAD_CLI_VERSION uv build --wheel --out-dir /wheels
RUN uv venv /opt/venv && uv pip install --python /opt/venv/bin/python /wheels/*.whl

FROM python:3.13-slim
LABEL org.opencontainers.image.source="https://github.com/adamtheturtle/coderpad-cli"
LABEL org.opencontainers.image.description="Upload CoderPad question starter code"
LABEL org.opencontainers.image.licenses="MIT"
COPY --from=build /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
ENTRYPOINT ["coderpad"]
