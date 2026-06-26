type BlobDesktopBridge = {
  closeWindow: () => Promise<void>;
  getAppInfo: () => Promise<{
    apiBaseUrl: string;
    platform: string;
  }>;
  getJson: <T>(route: string) => Promise<T>;
};

interface Window {
  blobDesktop: BlobDesktopBridge;
}
