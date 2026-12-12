if (context.get("busy")) return null;
context.set("busy", true);
const net = global.get("net");
const Buffer = global.get("Buffer");
const host = env.get("ICS_PLC_HOST") || "127.0.0.1";
const port = Number(env.get("ICS_PLC_PORT") || "1502");

function read(socket, transaction, functionCode, count) {
    return new Promise((resolve, reject) => {
        let received = Buffer.alloc(0);
        const request = Buffer.alloc(12);
        request.writeUInt16BE(transaction, 0);
        request.writeUInt16BE(6, 4);
        request[6] = 1;
        request[7] = functionCode;
        request.writeUInt16BE(count, 10);
        const cleanup = () => {
            socket.off("data", onData);
            socket.off("error", onError);
            socket.off("close", onClose);
        };
        const onError = (error) => { cleanup(); reject(error); };
        const onClose = () => onError(new Error("Connexion Modbus fermée"));
        const onData = (chunk) => {
            received = Buffer.concat([received, chunk]);
            if (received.length < 7) return;
            const size = 6 + received.readUInt16BE(4);
            if (size > 260 || size < 9) return onError(new Error("Longueur Modbus invalide"));
            if (received.length < size) return;
            if (received.readUInt16BE(0) !== transaction || received[7] !== functionCode) {
                return onError(new Error("Réponse Modbus invalide"));
            }
            cleanup();
            resolve(received.subarray(9, size));
        };
        socket.on("data", onData);
        socket.on("error", onError);
        socket.on("close", onClose);
        socket.write(request);
    });
}

const socket = net.createConnection({ host, port });
socket.setTimeout(800, () => socket.destroy(new Error("Délai Modbus dépassé")));
socket.on("error", () => {});
try {
    const registers = await read(socket, 1, 4, 3);
    const coils = await read(socket, 2, 1, 3);
    if (registers.length !== 6 || coils.length !== 1) throw new Error("Mapping Modbus incorrect");
    const sample = {
        ts: Date.now() / 1000,
        asset: "plc-water-01",
        source: "hmi",
        level: Math.min(100, registers.readUInt16BE(0) / 10),
        pressure: registers.readUInt16BE(2) / 100,
        flow: registers.readUInt16BE(4) / 10,
        pump: Boolean(coils[0] & 1),
        valve: Boolean(coils[0] & 2),
        alarm: Boolean(coils[0] & 4),
    };
    flow.set("latest", { ...sample, online: true });
    node.status({ fill: "green", shape: "dot", text: "lecture OK" });
    msg.payload = sample;
    msg.url = `${env.get("ICS_API") || "http://127.0.0.1:8080"}/api/v1/telemetry`;
    return msg;
} catch (error) {
    flow.set("latest", { online: false, error: error.message });
    node.status({ fill: "red", shape: "ring", text: error.message });
    return null;
} finally {
    socket.end();
    context.set("busy", false);
}
