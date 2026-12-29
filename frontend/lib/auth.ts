/** Return the refusal of a request, or null if it may pass. */
export function checkAuth(_request: Request): Response | null {
  if (!process.env.API_TOKEN) {
    return Response.json({ detail: "API_TOKEN must be set on the server" }, { status: 503 });
  }
  return null;
}
