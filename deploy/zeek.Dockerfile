FROM zeek/zeek:8.0
USER root
RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get update && apt-get install -y --no-install-recommends iproute2 iptables tcpdump && rm -rf /var/lib/apt/lists/*
COPY deploy/gateway.sh deploy/capture-modbus.sh /lab/
ENTRYPOINT ["sh", "/lab/gateway.sh"]
