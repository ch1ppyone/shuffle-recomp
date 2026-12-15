FROM debian:trixie-slim
RUN apt-get update && apt-get install -y --no-install-recommends python3-pyqt6.qtwebsockets \
    && rm -rf /var/lib/apt/lists/* \
    && python3 -c 'from PyQt6.QtWebSockets import QWebSocketServer'
WORKDIR /app
COPY launcher/relay.py .
USER 65532:65532
EXPOSE 27888
HEALTHCHECK --interval=30s --timeout=4s CMD ["python3","-c","import socket; socket.create_connection(('127.0.0.1',27888),2).close()"]
ENTRYPOINT ["python3","-B","relay.py","--bind","0.0.0.0","--port","27888"]
