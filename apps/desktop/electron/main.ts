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

ipcMain.handle("blob-api:post-json", async (_event, route: string, body: unknown) => {
  const safeRoute = route.startsWith("/") ? route : `/${route}`;
  const response = await fetch(`${apiBaseUrl}${safeRoute}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body)
  });
  if (!response.ok) {
    const text = await response.text();
    throw new Error(`Blob API ${response.status}: ${text}`);
  }
  return response.json();
});

ipcMain.handle("blob-api:post-audio", async (_event, route: string, audioBuffer: ArrayBuffer) => {
  const safeRoute = route.startsWith("/") ? route : `/${route}`;
  const boundary = `----BlobAudioBoundary${Date.now()}`;
  const filename = "audio.webm";

  const prefix = Buffer.from(
    `--${boundary}\r\nContent-Disposition: form-data; name="audio"; filename="${filename}"\r\nContent-Type: audio/webm\r\n\r\n`
  );
  const suffix = Buffer.from(`\r\n--${boundary}--\r\n`);
  const audioData = Buffer.from(audioBuffer);
  const formBody = Buffer.concat([prefix, audioData, suffix]);

  const response = await fetch(`${apiBaseUrl}${safeRoute}`, {
    method: "POST",
    headers: { "Content-Type": `multipart/form-data; boundary=${boundary}` },
    body: formBody
  });
  if (!response.ok) {
    const text = await response.text();
    throw new Error(`Blob API ${response.status}: ${text}`);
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
