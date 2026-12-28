import { NextResponse, type NextRequest } from "next/server";
import { checkAuth } from "./lib/auth";

// No matcher: every request needs the password, also for static files.
export function proxy(request: NextRequest) {
  return checkAuth(request) ?? NextResponse.next();
}
