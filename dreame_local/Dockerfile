ARG BUILD_FROM

# Web-UI bauen: Vite schreibt nach ../app/webui
FROM node:24-alpine AS ui
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build-only

FROM ${BUILD_FROM}

ENV LANG=C.UTF-8 \
    PYTHONUNBUFFERED=1

RUN apk add --no-cache python3 py3-pip \
 && python3 -m venv /opt/venv

COPY requirements.txt /tmp/requirements.txt
RUN /opt/venv/bin/pip install --no-cache-dir -r /tmp/requirements.txt

COPY app /app
COPY --from=ui /build/app/webui /app/webui
COPY run.sh /run.sh
RUN chmod a+x /run.sh

CMD [ "/run.sh" ]
