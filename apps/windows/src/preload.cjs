"use strict";
const { contextBridge } = require("electron");

// Lets the web app know it runs in the Windows client (platform = "windows").
contextBridge.exposeInMainWorld("naijatutorDesktop", { platform: "windows", version: process.env.npm_package_version || "1" });
