export const SITE_NAME = "Blob";
export const SITE_TITLE = "Blob — your sleepy AI companion";
export const SITE_DESCRIPTION =
  "Blob is a sleepy little AI companion who lives on your computer, remembers you, and helps when asked. Start with a free trial, then a simple monthly subscription.";
export const DEFAULT_OG_IMAGE = "/og-image.png";

export function resolveMetadataBase(): URL {
  const fallback = "https://blob.ponchii.com";

  try {
    return new URL(process.env.NEXT_PUBLIC_SITE_URL || fallback);
  } catch {
    return new URL(fallback);
  }
}
