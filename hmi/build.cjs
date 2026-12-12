const fs = require("node:fs");
const path = require("node:path");
const fromFile = (name) => fs.readFileSync(path.join(__dirname, name), "utf8");
const z = "water-hmi";
const flows = [
    { id: z, type: "tab", label: "Supervision de la station" },
    { id: "poll", z, type: "inject", name: "Échantillonnage 1 Hz", repeat: "1", once: true, onceDelay: 1, x: 150, y: 100, wires: [["modbus"]] },
    { id: "modbus", z, type: "function", name: "Lecture Modbus", func: fromFile("poll.js"), outputs: 1, x: 370, y: 100, wires: [["submit"]] },
    { id: "submit", z, type: "http request", name: "Collecteur physique", method: "POST", ret: "obj", url: "", x: 600, y: 100, wires: [[]] },
    { id: "page", z, type: "http in", name: "IHM", method: "get", url: "/hmi", x: 130, y: 180, wires: [["template"]] },
    { id: "template", z, type: "template", name: "Station d’eau", field: "payload", fieldType: "msg", format: "html", syntax: "plain", template: fromFile("index.html"), x: 360, y: 180, wires: [["response"]] },
    { id: "sample", z, type: "http in", name: "Dernière mesure", method: "get", url: "/hmi/measurement", x: 160, y: 260, wires: [["state"]] },
    { id: "state", z, type: "function", name: "État de l’acquisition", func: "msg.payload = flow.get('latest') || { online: false }; return msg;", outputs: 1, x: 380, y: 260, wires: [["response"]] },
    { id: "response", z, type: "http response", name: "Réponse HTTP", x: 630, y: 180, wires: [] },
];
fs.writeFileSync(path.join(__dirname, "flows.json"), JSON.stringify(flows, null, 2));
