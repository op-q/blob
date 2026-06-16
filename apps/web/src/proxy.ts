import type { NextRequest } from "next/server";
import { NextResponse } from "next/server";

function isApiPath(pathname: string) {
  return pathname === "/api" || pathname.startsWith("/api/");
}

function isBrowserPageRequest(request: NextRequest) {
  const accept = request.headers.get("accept") ?? "";
  return (
    (request.method === "GET" || request.method === "HEAD") &&
    accept.includes("text/html")
  );
}

export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;

  if (pathname === "/") {
    return NextResponse.next();
  }

  if (isApiPath(pathname) && !isBrowserPageRequest(request)) {
    return NextResponse.next();
  }

  const url = request.nextUrl.clone();
  url.pathname = "/";
  url.search = "";
  return NextResponse.redirect(url);
}

export const config = {
  matcher: ["/((?!_next|.*\\..*).*)"]
};
