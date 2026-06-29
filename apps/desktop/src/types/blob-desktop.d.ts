type BlobDesktopBridge = {
  closeWindow: () => Promise<void>;
  getAppInfo: () => Promise<{
    apiBaseUrl: string;
    platform: string;
  }>;
  getJson: <T>(route: string) => Promise<T>;
  postJson: <T>(route: string, body: unknown) => Promise<T>;
  postAudio: <T>(route: string, audioBuffer: ArrayBuffer) => Promise<T>;
};

interface Window {
  blobDesktop: BlobDesktopBridge;
}

type BlobMessage = {
  role: "user" | "blob";
  text: string;
};

type BlobApiResponse = {
  face_state: string;
  caption: string;
  speech: string;
  energy?: number;
  transcript?: string;
  error?: string;
  face_intensity?: number;
  face_variant?: string;
  prop?: number;
};
