FROM nodered/node-red:4.1
USER root
RUN if command -v apk >/dev/null; then apk add --no-cache iproute2; else apt-get update && apt-get install -y --no-install-recommends iproute2 && rm -rf /var/lib/apt/lists/*; fi
COPY hmi /hmi
RUN node /hmi/build.cjs
ENTRYPOINT ["sh", "-ec", "ip route replace 10.10.10.0/24 via 10.10.20.1; exec node /usr/src/node-red/node_modules/node-red/red.js --userDir /data --settings /hmi/settings.cjs /hmi/flows.json"]
