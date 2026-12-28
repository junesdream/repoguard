import { checkAuth } from "@/lib/auth";
import { callBackend } from "@/lib/backend";
import { isReviewId } from "@/lib/review-id";

export const maxDuration = 300;

export async function GET(request: Request, context: RouteContext<"/api/reviews/[id]/events">) {
  const refusal = checkAuth(request);
  if (refusal) return refusal;
  const { id } = await context.params;
  if (!isReviewId(id)) return Response.json({ detail: "Unknown review" }, { status: 404 });

  const answer = await callBackend(`/reviews/${id}/events`, { signal: request.signal });
  // no-transform: compression would hold the events back.
  answer.headers.set("Cache-Control", "no-cache, no-transform");
  answer.headers.set("X-Accel-Buffering", "no");
  return answer;
}
