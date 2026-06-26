import { app, BrowserWindow, ipcMain, shell } from "electron";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const apiBaseUrl = process.env.BLOB_API_URL ?? "http://127.0.0.1:8000";
const devServerUrl = process.env.BLOB_DESKTOP_DEV_SERVER_URL;

let mainWindow: BrowserWindow | null = null;

async function createWindow(): Promise<void> {
  mainWindow = new BrowserWindow({
    width: 320,
    height: 380,
    minWidth: 240,
    minHeight: 280,
    title: "Blob",
    alwaysOnTop: true,
    backgroundColor: "#00000000",
    frame: false,
    hasShadow: false,
    resizable: true,
    roundedCorners: false,
    show: false,
    transparent: true,
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
      preload: path.join(__dirname, "preload.js")
    }
  });
  mainWindow.setAlwaysOnTop(true, "floating");
  mainWindow.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true });

  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    void shell.openExternal(url);
    return { action: "deny" };
  });

  mainWindow.once("ready-to-show", () => {
    mainWindow?.show();
  });

  if (devServerUrl) {
    await mainWindow.loadURL(devServerUrl);
    return;
  }

  await mainWindow.loadFile(path.join(__dirname, "../dist/index.html"));
}

ipcMain.handle("blob-api:get", async (_event, route: string) => {
  const safeRoute = route.startsWith("/") ? route : `/${route}`;
  const response = await fetch(`${apiBaseUrl}${safeRoute}`);
  if (!response.ok) {
    throw new Error(`Blob API ${response.status}: ${response.statusText}`);
  }
  return response.json();
});

ipcMain.handle("blob-desktop:info", () => ({
  apiBaseUrl,
  platform: process.platform
}));

ipcMain.handle("blob-window:close", () => {
  mainWindow?.close();
});

app.whenReady().then(() => {
  void createWindow();

  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      void createWindow();
    }
  });
});

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") {
    app.quit();
  }
});
