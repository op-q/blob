import { contextBridge, ipcRenderer } from "electron";

contextBridge.exposeInMainWorld("blobDesktop", {
  closeWindow: () => ipcRenderer.invoke("blob-window:close"),
  getAppInfo: () => ipcRenderer.invoke("blob-desktop:info"),
  getJson: (route: string) => ipcRenderer.invoke("blob-api:get", route),
  postJson: (route: string, body: unknown) =>
    ipcRenderer.invoke("blob-api:post-json", route, body),
  postAudio: (route: string, audioBuffer: ArrayBuffer) =>
    ipcRenderer.invoke("blob-api:post-audio", route, audioBuffer)
});
