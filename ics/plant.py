"""Procédé virtuel et serveur Modbus limité aux lectures de supervision."""

import argparse
import math
import random
import socketserver
import struct
import threading
import time
from dataclasses import dataclass, field


@dataclass
class Plant:
    level: float = 55.0
    pump: bool = False
    valve: bool = True
    pressure: float = 1.5
    flow: float = 2.0
    alarm: bool = False
    rng: random.Random = field(default_factory=lambda: random.Random(42))

    def step(self, seconds=1.0, demand=1.0, valid=True):
        self.alarm = not valid or self.pressure > 5.0
        self.valve = not self.alarm
        if self.alarm or self.level >= 80:
            self.pump = False
        elif self.level < 30:
            self.pump = True
        inlet = 5.0 if self.pump else 0.0
        outlet = 2.0 * demand if self.valve else 0.0
        # A capacity of 450 L; a one-second step adds (Qin - Qout) liters.
        self.level = min(100.0, max(0.0, self.level + 100 * (inlet - outlet) * seconds / 450))
        self.pressure = 0.8 + self.level * 0.012 + (0.65 if self.pump else 0)
        self.flow = outlet
        return self.measure(valid)

    def measure(self, valid=True):
        return {
            "level": round(self.level + self.rng.uniform(-0.035, 0.035), 2) if valid else None,
            "pressure": round(self.pressure + self.rng.uniform(-0.03, 0.03), 3) if valid else None,
            "flow": round(max(0, self.flow + self.rng.uniform(-0.05, 0.05)), 3) if valid else None,
            "pump": self.pump,
            "valve": self.valve,
            "alarm": self.alarm,
        }


class ModbusReader(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(10)
        while header := self.rfile.read(7):
            if len(header) != 7:
                return
            transaction, protocol, size, unit = struct.unpack(">HHHB", header)
            if protocol != 0 or not 2 <= size <= 254:
                return
            request = self.rfile.read(size - 1)
            if len(request) != size - 1:
                return
            reply = self.response(request)
            self.wfile.write(struct.pack(">HHHB", transaction, 0, len(reply) + 1, unit) + reply)

    def response(self, request):
        function = request[0]
        if function not in (1, 4):
            return bytes([function | 128, 1])
        if len(request) != 5:
            return bytes([function | 128, 3])
        start, count = struct.unpack(">HH", request[1:])
        values = self.server.registers if function == 4 else self.server.coils
        if not count:
            return bytes([function | 128, 3])
        if start + count > len(values):
            return bytes([function | 128, 2])
        selection = values[start : start + count]
        if function == 4:
            return bytes([4, count * 2]) + struct.pack(f">{count}H", *selection)
        return bytes([1, 1, sum(int(value) << index for index, value in enumerate(selection))])


class PlantServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=1502)
    args = parser.parse_args()
    plant = Plant()
    with PlantServer((args.bind, args.port), ModbusReader) as server:
        server.registers = (550, 150, 20)
        server.coils = (False, True, False)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        print(f"Procédé virtuel en écoute sur {args.bind}:{args.port}", flush=True)
        tick = 0
        while True:
            data = plant.step(demand=1 + 0.14 * math.sin(tick / 24))
            server.registers = tuple(round(data[tag] * scale) for tag, scale in (
                ("level", 10), ("pressure", 100), ("flow", 10),
            ))
            server.coils = data["pump"], data["valve"], data["alarm"]
            tick += 1
            time.sleep(1)


if __name__ == "__main__":
    main()
