import type { Finding } from "@/lib/api";

const SEVERITY: Record<string, string> = {
  high: "bg-red-100 text-red-900 dark:bg-red-950 dark:text-red-200",
  medium: "bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-200",
  low: "bg-sky-100 text-sky-900 dark:bg-sky-950 dark:text-sky-200",
};

/** Everything here comes from the LLM or the pull request: render it as text only. */
export function FindingCard({
  finding,
  decision,
  disabled,
  onDecide,
}: {
  finding: Finding;
  decision: boolean | undefined;
  disabled: boolean;
  onDecide?: (approved: boolean) => void; // without it, there are no buttons
}) {
  return (
    <article
      className={`rounded-xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900 ${
        finding.verified ? "" : "opacity-60 grayscale"
      }`}
    >
      <div className="flex flex-wrap items-center gap-2 text-xs">
        {/* The number that error messages of the backend use */}
        <span className="text-zinc-500">#{finding.index}</span>
        <span className={`rounded-full px-2 py-0.5 font-medium ${SEVERITY[finding.severity] ?? ""}`}>
          {finding.severity}
        </span>
        <span>{finding.category}</span>
        <span className="text-zinc-500">source: {finding.source}</span>
        {!finding.verified && <span className="font-medium">unverified, will not be posted</span>}
      </div>
      <h2 className="mt-2 font-mono text-sm font-semibold break-all">
        {finding.file}:{finding.line}
      </h2>
      <p className="mt-2 break-words">{finding.reason}</p>
      <pre className="mt-2 overflow-x-auto rounded-lg bg-zinc-100 p-2 text-sm dark:bg-zinc-950">
        <code>{finding.code_quote}</code>
      </pre>
      {finding.rule_quote && (
        <blockquote className="mt-2 border-l-2 border-zinc-300 pl-3 text-sm break-words text-zinc-600 dark:border-zinc-700 dark:text-zinc-400">
          {finding.rule_quote}
        </blockquote>
      )}
      {finding.problems.length > 0 && (
        <ul className="mt-2 list-disc pl-5 text-sm">
          {finding.problems.map((problem) => (
            <li key={problem} className="break-words">
              {problem}
            </li>
          ))}
        </ul>
      )}
      {onDecide && (
        <div className="mt-3 flex gap-2">
          {[true, false].map((approved) => (
            <button
              key={String(approved)}
              type="button"
              aria-pressed={decision === approved}
              disabled={disabled}
              onClick={() => onDecide(approved)}
              className={`rounded-lg border px-3 py-1.5 text-sm font-medium disabled:cursor-not-allowed disabled:opacity-60 ${
                decision !== approved
                  ? "border-zinc-300 dark:border-zinc-700"
                  : approved
                    ? "border-green-700 bg-green-700 text-white"
                    : "border-red-700 bg-red-700 text-white"
              }`}
            >
              {approved ? "Approve" : "Reject"}
            </button>
          ))}
        </div>
      )}
    </article>
  );
}
