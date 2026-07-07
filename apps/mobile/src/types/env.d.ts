declare namespace NodeJS {
  interface ProcessEnv {
    EXPO_PUBLIC_SUPABASE_URL?: string;
    EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY?: string;
    EXPO_PUBLIC_SUPABASE_ANON_KEY?: string;
    EXPO_PUBLIC_BLOB_API_URL?: string;
    EXPO_PUBLIC_BLOB_FACE_RENDERER?: "rive" | "none";
    EXPO_PUBLIC_BLOB_FACE_FALLBACK?: "mascot" | "blank";
    EXPO_PUBLIC_BLOB_RIVE_URL?: string;
    EXPO_PUBLIC_BLOB_RIVE_ARTBOARD?: string;
    EXPO_PUBLIC_BLOB_RIVE_STATE_MACHINE?: string;
  }
}
