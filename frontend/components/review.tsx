"use client";

import { useState } from "react";
import { errorDetail, STEPS, type Findings } from "@/lib/api";
import { FindingCard } from "./finding-card";
import { ErrorBox, PRIMARY_BUTTON } from "./ui";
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
    <ol aria-label="Progress" className="space-y-1 font-mono text-sm">
      {STEPS.map((step) => {
        const finished = steps.includes(step);
        const running = step === current;
        return (
          <li key={step} className={finished || running ? "" : "text-zinc-400 dark:text-zinc-600"}>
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
  const complete = verified.every((finding) => finding.index in decisions);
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
              className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-200"
            >
              <p className="font-medium">{title}</p>
              <p className="font-mono break-all">{files.join(", ")}</p>
            </div>
          ),
      )}

      {data.findings.length === 0 && <p>No findings.</p>}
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
      {outcome ? (
        <Outcome url={outcome.review_url} />
      ) : (
        ready && (
          <button
            type="button"
            onClick={post}
            disabled={!complete || sending}
            className={`${PRIMARY_BUTTON} w-full sm:w-auto`}
          >
            {sending
              ? "Sending…"
              : locked
                ? "Retry"
                : count === 0
                  ? "Finish without posting"
                  : `Post ${count} ${count === 1 ? "comment" : "comments"}`}
          </button>
        )
      )}
    </div>
  );
}

function Outcome({ url }: { url: string | null }) {
  return (
    <p role="status" className="rounded-lg border border-zinc-300 p-3 dark:border-zinc-700">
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
