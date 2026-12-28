import "server-only";

/** A refusal for a POST that another website could have caused (CSRF), else null. */
export function checkPost(request: Request): Response | null {
  const site = request.headers.get("sec-fetch-site");
  if (site !== null && site !== "same-origin") {
    return Response.json({ detail: "Cross-site requests are not allowed" }, { status: 403 });
  }
  const type = request.headers.get("content-type")?.split(";")[0].trim().toLowerCase();
  if (type !== "application/json") {
    return Response.json({ detail: "Content-Type must be application/json" }, { status: 415 });
  }
  return null;
}

/**
 * Send a request to the backend, with the token. Only the status, the content type and the
 * body of the answer are passed on.
 *
 * Own failures are 503, never 502: for the page, a 502 means that posting failed and that
 * the decisions are saved.
 */
export async function callBackend(
  path: string,
  init: { method?: "POST"; body?: string; signal?: AbortSignal } = {},
): Promise<Response> {
  const base = (process.env.BACKEND_URL || "http://localhost:8000").replace(/\/+$/, "");
  const headers: Record<string, string> = {
    Authorization: `Bearer ${process.env.API_TOKEN}`,
  };
  if (init.body !== undefined) headers["Content-Type"] = "application/json";
  let answer: Response;
  try {
    answer = await fetch(base + path, {
      ...init,
      headers,
      cache: "no-store",
      redirect: "error",
    });
  } catch {
    return Response.json({ detail: "The backend is not reachable" }, { status: 503 });
  }
  if (answer.status === 401) {
    return Response.json({ detail: "The backend refused the API token" }, { status: 503 });
  }
  return new Response(answer.body, {
    status: answer.status,
    headers: { "Content-Type": answer.headers.get("content-type") ?? "application/json" },
  });
}
