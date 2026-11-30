module.exports = {
    uiHost: process.env.RED_HOST || "127.0.0.1",
    uiPort: Number(process.env.RED_PORT || 1880),
    httpAdminRoot: "/editor",
    httpNodeRoot: "/",
    functionExternalModules: false,
    contextStorage: {
        default: { module: "localfilesystem" }
    },
    logging: {
        console: {
            level: "info",
            metrics: false,
            audit: false
        }
    },
    editorTheme: {
        projects: { enabled: false }
    }
};
