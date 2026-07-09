import { NextResponse } from "next/server";

import { AuthError } from "./supabase-admin";

export function jsonError(message: string, status: number) {
  return NextResponse.json({ error: message }, { status });
}

export function errorResponse(error: unknown) {
  if (error instanceof AuthError) {
    return jsonError(error.message, 401);
  }

  const message = error instanceof Error ? error.message : "Something went wrong.";
  return jsonError(message, 500);
}
