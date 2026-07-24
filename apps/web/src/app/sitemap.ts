import type { MetadataRoute } from "next";

import { resolveMetadataBase } from "../lib/metadata";

export default function sitemap(): MetadataRoute.Sitemap {
  const base = resolveMetadataBase();
  const toUrl = (path: string) => new URL(path, base).toString();

  return [
    { url: toUrl("/"), priority: 1 },
    { url: toUrl("/privacy"), priority: 0.3 },
    { url: toUrl("/terms"), priority: 0.3 }
  ];
}
