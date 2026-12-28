import { checkAuth } from "@/lib/auth";
import { callBackend, checkPost } from "@/lib/backend";

export async function POST(request: Request) {
  const refusal = checkAuth(request) ?? checkPost(request);
  if (refusal) return refusal;
  return callBackend("/reviews", { method: "POST", body: await request.text() });
}
