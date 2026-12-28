import type { Finding } from "@/lib/api";

const SEVERITY: Record<string, string> = {
  high: "bg-red-950 text-red-200",
  medium: "bg-amber-950 text-amber-200",
  low: "bg-sky-950 text-sky-200",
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
      className={`rounded-xl border bg-zinc-900 p-4 shadow-[0_0_10px_rgba(192,192,192,0.18)] ${
        // Muted without opacity, so that the card stays solid
        finding.verified ? "border-[#c0c0c0]/35" : "border-dashed border-[#c0c0c0]/35 text-zinc-400 grayscale"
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
      <pre className="mt-2 overflow-x-auto rounded-lg bg-black p-2 text-sm">
        <code>{finding.code_quote}</code>
      </pre>
      {finding.rule_quote && (
        <blockquote className="mt-2 border-l-2 border-zinc-700 pl-3 text-sm break-words text-zinc-400">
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
              className={`rounded-lg border px-3 py-1.5 text-sm font-medium disabled:cursor-not-allowed disabled:opacity-50 ${
                approved
                  ? decision === true
                    ? "border-green-500 bg-green-500 text-black ring-2 ring-green-300 ring-offset-2 ring-offset-zinc-900"
                    : "border-green-500 text-green-400 enabled:hover:bg-green-950"
                  : decision === false
                    ? "border-red-600 bg-red-600 text-white ring-2 ring-red-300 ring-offset-2 ring-offset-zinc-900"
                    : "border-red-500 text-red-400 enabled:hover:bg-red-950"
              }`}
            >
              {decision === approved && <span aria-hidden>✓ </span>}
              {approved ? "Approve" : "Reject"}
            </button>
          ))}
        </div>
      )}
    </article>
  );
}
