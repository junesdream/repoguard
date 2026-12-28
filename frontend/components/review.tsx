"use client";

import Link from "next/link";
import { useState } from "react";
import { errorDetail, STEPS, type Findings } from "@/lib/api";
import { FindingCard } from "./finding-card";
import { ErrorBox, POST_BUTTON, SKIP_BUTTON } from "./ui";
import { useReviewEvents } from "./use-review-events";

export function Review({ id }: { id: string }) {
  const { steps, findings, done, error, ended } = useReviewEvents(id);

  return (
    <div className="space-y-6">
      {!findings && !error && <Progress steps={steps} />}
      {error && <ErrorBox message={error} onReload />}
      {findings && <Result id={id} data={findings} done={done} ready={ended && !error} />}
    </div>
  );
}

function Progress({ steps }: { steps: string[] }) {
  const current = STEPS.find((step) => !steps.includes(step));
  return (
    <ol aria-label="Progress" className="space-y-1 rounded-lg border border-zinc-800 bg-zinc-950 p-3 font-mono text-sm">
      {STEPS.map((step) => {
        const finished = steps.includes(step);
        const running = step === current;
        return (
          <li key={step} className={finished || running ? "" : "text-zinc-500"}>
            <span aria-hidden className={`inline-block w-6 ${running ? "animate-pulse" : ""}`}>
              {finished ? "✓" : running ? "●" : "○"}
            </span>
            {step}
            <span className="sr-only">
              {finished ? " finished" : running ? " running" : " waiting"}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

function Result({
  id,
  data,
  done,
  ready,
}: {
  id: string;
  data: Findings;
  done: { review_url: string | null } | null;
  ready: boolean;
}) {
  const [decisions, setDecisions] = useState<Record<string, boolean>>({});
  const [sending, setSending] = useState(false);
  const [locked, setLocked] = useState(false); // the backend has saved the decisions
  const [posted, setPosted] = useState<{ review_url: string | null } | null>(null);
  const [error, setError] = useState<{ message: string; reload: boolean } | null>(null);

  const outcome = done ?? posted;
  const verified = data.findings.filter((finding) => finding.verified);
  const decided = verified.filter((finding) => finding.index in decisions).length;
  const complete = decided === verified.length;
  const count = verified.filter((finding) => decisions[finding.index]).length;

  async function post() {
    setSending(true);
    setError(null);
    try {
      const response = await fetch(`/api/reviews/${id}/decision`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ decisions }),
      });
      if (response.ok) {
        setPosted(await response.json());
      } else {
        if (response.status === 502) setLocked(true);
        setError({ message: await errorDetail(response), reload: response.status === 409 });
      }
    } catch {
      setError({ message: "The request failed. Check your connection.", reload: true });
    } finally {
      setSending(false);
    }
  }

  const warnings = [
    ["Skipped files (not reviewed)", data.skipped_files],
    ["Failed files (not scanned)", data.failed_files],
    ["Missing rule files", data.missing_files],
  ] as const;

  return (
    <div className="space-y-4">
      {warnings.map(
        ([title, files]) =>
          files.length > 0 && (
            <div
              key={title}
              className="rounded-lg border border-amber-900 bg-amber-950 p-3 text-sm text-amber-200"
            >
              <p className="font-medium">{title}</p>
              <p className="font-mono break-all">{files.join(", ")}</p>
            </div>
          ),
      )}

      {data.findings.length === 0 && <p className="rounded-lg border border-zinc-800 bg-zinc-950 p-3">No findings.</p>}
      {data.findings.map((finding) => (
        <FindingCard
          key={finding.index}
          finding={finding}
          decision={decisions[finding.index]}
          disabled={!ready || sending || locked}
          onDecide={
            finding.verified && !outcome
              ? (approved) => setDecisions((old) => ({ ...old, [finding.index]: approved }))
              : undefined
          }
        />
      ))}

      {error && !outcome && <ErrorBox message={error.message} onReload={error.reload} />}
      <div>
        <div className="flex flex-wrap items-start gap-3">
          {!outcome && ready && (
            <div className="w-full rounded-lg bg-black sm:w-fit">
              <button
                type="button"
                onClick={post}
                disabled={!complete || sending}
                className={`${count === 0 ? SKIP_BUTTON : POST_BUTTON} w-full sm:w-auto`}
              >
                {sending
                  ? "Sending…"
                  : locked
                    ? "Retry"
                    : count === 0
                      ? "Finish without posting"
                      : `Post ${count} ${count === 1 ? "comment" : "comments"}`}
              </button>
            </div>
          )}
          <Link
            href="/"
            className="inline-block rounded-lg border border-zinc-600 bg-zinc-800 px-4 py-2 font-medium text-zinc-100 hover:bg-zinc-700"
          >
            New review
          </Link>
        </div>
        {!outcome && ready && !complete && (
          <p className="mt-2 w-fit rounded bg-black px-1 text-sm text-zinc-400">
            Decide on every finding first ({verified.length - decided} left)
          </p>
        )}
        {outcome && <Outcome url={outcome.review_url} />}
      </div>
    </div>
  );
}

function Outcome({ url }: { url: string | null }) {
  return (
    <p role="status" className="rounded-lg border border-zinc-700 bg-zinc-950 p-3">
      {url === null ? (
        "Nothing was posted."
      ) : url.startsWith("https://github.com/") ? (
        <a href={url} target="_blank" rel="noopener noreferrer" className="underline">
          View the posted review on GitHub
        </a>
      ) : (
        <span className="break-all">Posted: {url}</span>
      )}
    </p>
  );
}
