import { checkAuth } from "@/lib/auth";
import { callBackend, checkPost } from "@/lib/backend";
import { isReviewId } from "@/lib/review-id";

export async function POST(
  request: Request,
  context: RouteContext<"/api/reviews/[id]/decision">,
) {
  const refusal = checkAuth(request) ?? checkPost(request);
  if (refusal) return refusal;
  const { id } = await context.params;
  if (!isReviewId(id)) return Response.json({ detail: "Unknown review" }, { status: 404 });
  return callBackend(`/reviews/${id}/decision`, { method: "POST", body: await request.text() });
}
