import { createHash, timingSafeEqual } from "node:crypto";

/** Compare without telling by the response time how much of a guess was right. */
function sameSecret(given: string, expected: string): boolean {
  // Hashes have one length, which timingSafeEqual needs.
  const hash = (value: string) => createHash("sha256").update(value).digest();
  return timingSafeEqual(hash(given), hash(expected));
}

/** Return the refusal of a request, or null if it may pass. */
export function checkAuth(request: Request): Response | null {
  const { UI_PASSWORD: password, API_TOKEN: token } = process.env;
  if (!password || !token) {
    return Response.json(
      { detail: "UI_PASSWORD and API_TOKEN must be set on the server" },
      { status: 503 },
    );
  }
  const header = request.headers.get("authorization") ?? "";
  const match = /^basic +([A-Za-z0-9+/]+=*)$/i.exec(header);
  if (match) {
    const credentials = Buffer.from(match[1], "base64").toString("utf8");
    const colon = credentials.indexOf(":"); // any user name, the password may contain ":"
    if (colon !== -1 && sameSecret(credentials.slice(colon + 1), password)) return null;
  }
  return Response.json(
    { detail: "Not authenticated" },
    {
      status: 401,
      headers: { "WWW-Authenticate": 'Basic realm="RepoGuard", charset="UTF-8"' },
    },
  );
}
