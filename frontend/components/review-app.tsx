"use client";

import { useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";
import { errorDetail } from "@/lib/api";
import { isReviewId } from "@/lib/review-id";
import { Review } from "./review";
import { ErrorBox, PRIMARY_BUTTON } from "./ui";

export function ReviewApp() {
  const id = useSearchParams().get("id");
  const [prUrl, setPrUrl] = useState("");
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastId, setLastId] = useState(id);

  // Back on the start page (no id): empty the input. Adjusting state during render avoids an extra effect pass.
  if (id !== lastId) {
    setLastId(id);
    if (id === null) {
      setPrUrl("");
      setError(null);
    }
  }

  async function start(event: FormEvent) {
    event.preventDefault();
    setStarting(true);
    setError(null);
    try {
      const response = await fetch("/api/reviews", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pr_url: prUrl.trim() }),
      });
      if (!response.ok) {
        setError(await errorDetail(response));
      } else {
        const { review_id } = await response.json();
        // Keeps the review on reload. Next.js updates useSearchParams.
        window.history.pushState(null, "", `?id=${encodeURIComponent(review_id)}`);
      }
    } catch {
      setError("The request failed. Check your connection.");
    } finally {
      setStarting(false);
    }
  }

  return (
    <div className="mt-6 space-y-6">
      <form onSubmit={start} className="flex flex-col gap-2 sm:flex-row">
        <input
          type="url"
          required
          value={prUrl}
          onChange={(event) => setPrUrl(event.target.value)}
          placeholder="https://github.com/owner/repo/pull/1"
          aria-label="Pull request URL"
          className="min-w-0 flex-1 rounded-lg border border-[#c0c0c0]/70 bg-zinc-900 px-3 py-2 shadow-[0_0_10px_rgba(192,192,192,0.3)] placeholder:text-zinc-500 focus:border-[#c0c0c0] focus:shadow-[0_0_16px_rgba(192,192,192,0.65)]"
        />
        <button type="submit" disabled={starting} className={PRIMARY_BUTTON}>
          Review
        </button>
      </form>
      {error && <ErrorBox message={error} />}
      {id !== null &&
        (isReviewId(id) ? <Review key={id} id={id} /> : <ErrorBox message="Unknown review" />)}
    </div>
  );
}
