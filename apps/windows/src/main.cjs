"use strict";
/**
 * NaijaTutor AI for Windows.
 *
 * A thin client: it shows the hosted NaijaTutor web app (accounts, Premium and
 * limits all live on the server). Node integration is off, the page is
 * sandboxed, and only the app's own origin and Paystack checkout load inside
 * the window; other links open in the default browser.
 */
const path = require("node:path");
const fs = require("node:fs");
const { app, BrowserWindow, Menu, shell, session } = require("electron");
const { classify, normaliseAppUrl } = require("./policy.cjs");

function loadAppUrl() {
  const fromEnv = process.env.NAIJATUTOR_APP_URL;
  if (fromEnv) return normaliseAppUrl(fromEnv);
  const configPath = path.join(__dirname, "..", "app-config.json");
  const config = JSON.parse(fs.readFileSync(configPath, "utf8"));
  return normaliseAppUrl(config.appUrl);
}

const APP_URL = loadAppUrl();
const HOME = `${APP_URL.href.replace(/\/$/, "")}/naija`;
let win = null;

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on("second-instance", () => {
    if (win) {
      if (win.isMinimized()) win.restore();
      win.focus();
    }
  });
}

function createWindow() {
  win = new BrowserWindow({
    width: 1200,
    height: 820,
    minWidth: 380,
    minHeight: 560,
    title: "NaijaTutor AI",
    backgroundColor: "#fdfcf9",
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, "preload.cjs"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      spellcheck: true,
    },
  });
  win.webContents.setUserAgent(`${win.webContents.getUserAgent()} NaijaTutorApp/windows`);

  win.webContents.setWindowOpenHandler(({ url }) => {
    const verdict = classify(url, APP_URL);
    if (verdict === "inside") {
      // Receipts and similar pages open as a child window inside the app.
      return { action: "allow", overrideBrowserWindowOptions: { autoHideMenuBar: true } };
    }
    if (verdict === "external") void shell.openExternal(url);
    return { action: "deny" };
  });

  win.webContents.on("will-navigate", (event, url) => {
    if (url.startsWith("naijatutor-retry://")) {
      event.preventDefault();
      void win.loadURL(HOME);
      return;
    }
    const verdict = classify(url, APP_URL);
    if (verdict !== "inside") {
      event.preventDefault();
      if (verdict === "external") void shell.openExternal(url);
    }
  });

  win.webContents.on("did-fail-load", (_event, code, _desc, url, isMainFrame) => {
    if (isMainFrame && code !== -3 /* aborted */ && !String(url).startsWith("file:")) {
      void win.loadFile(path.join(__dirname, "offline.html"));
    }
  });

  void win.loadURL(HOME);
}

app.whenReady().then(() => {
  Menu.setApplicationMenu(null);
  // The web app never needs camera/mic/location from the desktop shell.
  session.defaultSession.setPermissionRequestHandler((_wc, permission, done) => {
    done(permission === "clipboard-sanitized-write" || permission === "notifications");
  });
  createWindow();
  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on("window-all-closed", () => app.quit());
