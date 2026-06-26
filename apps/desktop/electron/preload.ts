import { contextBridge, ipcRenderer } from "electron";

contextBridge.exposeInMainWorld("blobDesktop", {
  closeWindow: () => ipcRenderer.invoke("blob-window:close"),
  getAppInfo: () => ipcRenderer.invoke("blob-desktop:info"),
  getJson: (route: string) => ipcRenderer.invoke("blob-api:get", route)
});
