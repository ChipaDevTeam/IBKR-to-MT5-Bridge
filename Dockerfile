FROM python:3.12-slim AS build
WORKDIR /src
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir build && python -m build --wheel --outdir /dist

FROM python:3.12-slim
RUN useradd --system --create-home --home-dir /home/bridge bridge \
 && mkdir -p /data /etc/ibkr-mt5-bridge \
 && chown bridge:bridge /data
COPY --from=build /dist/*.whl /tmp/
RUN pip install --no-cache-dir /tmp/*.whl && rm /tmp/*.whl
COPY config.example.toml /etc/ibkr-mt5-bridge/config.toml

USER bridge
# Inside a container the server must bind all interfaces for port publishing to work, which
# requires a token (>= 16 chars). Supply IBKR_BRIDGE_AUTH_TOKEN at run time. Publish the port
# on loopback only:  docker run -p 127.0.0.1:9000:9000 ...
ENV IBKR_BRIDGE_HOST=0.0.0.0 \
    IBKR_BRIDGE_ALLOW_REMOTE=1 \
    IBKR_BRIDGE_STATE_DB=/data/state.db \
    PYTHONUNBUFFERED=1
VOLUME ["/data"]
EXPOSE 9000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
  CMD ibkr-mt5-bridge send --token "${IBKR_BRIDGE_AUTH_TOKEN}" '{"type":"ping"}' | grep -q pong
ENTRYPOINT ["ibkr-mt5-bridge"]
CMD ["run", "-c", "/etc/ibkr-mt5-bridge/config.toml"]
