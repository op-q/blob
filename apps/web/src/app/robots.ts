import type { MetadataRoute } from "next";

import { resolveMetadataBase } from "../lib/metadata";

export default function robots(): MetadataRoute.Robots {
  const sitemap = new URL("/sitemap.xml", resolveMetadataBase()).toString();

  return {
    rules: [
      {
        userAgent: "*",
        allow: "/",
        disallow: ["/api/", "/_next/"]
      }
    ],
    sitemap
  };
}
