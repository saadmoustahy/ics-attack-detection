module.exports = {
    uiPort: 1880,
    httpAdminRoot: false,
    functionGlobalContext: { net: require("node:net"), Buffer },
    telemetry: { enabled: false },
};
