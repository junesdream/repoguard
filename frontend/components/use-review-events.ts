import { useEffect, useState } from "react";
import { errorDetail, type Findings } from "@/lib/api";
import { createSseParser, type ServerEvent } from "@/lib/sse";

export type ReviewState = {
  steps: string[]; // finished steps
  findings: Findings | null;
  done: { review_url: string | null } | null;
  error: string | null;
  ended: boolean; // the stream is over
};

const START: ReviewState = { steps: [], findings: null, done: null, error: null, ended: false };

function apply(state: ReviewState, { event, data }: ServerEvent): ReviewState {
  const value = JSON.parse(data);
  if (event === "progress") return { ...state, steps: [...state.steps, value.node] };
  if (event === "findings") return { ...state, findings: value };
  if (event === "done") return { ...state, done: value };
  if (event === "error") return { ...state, error: value.message };
  return state;
}

/**
 * Read the events of a review once, until the stream ends.
 *
 * Not with EventSource: it would connect again and again after the end of the stream.
 */
export function useReviewEvents(id: string): ReviewState {
  const [state, setState] = useState(START);

  useEffect(() => {
    const abort = new AbortController();

    async function read() {
      let current = START;
      const show = (next: ReviewState) => {
        current = next;
        if (!abort.signal.aborted) setState(next);
      };
      show(START);
      try {
        const response = await fetch(`/api/reviews/${id}/events`, {
          signal: abort.signal,
          cache: "no-store",
        });
        if (!response.ok || !response.body) {
          show({ ...current, error: await errorDetail(response), ended: true });
          return;
        }
        const parse = createSseParser();
        const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
        for (;;) {
          const { done, value } = await reader.read();
          if (done) break;
          for (const event of parse(value)) show(apply(current, event));
        }
      } catch {
        // A broken connection is judged like an early end.
      }
      const incomplete = !current.findings && !current.error;
      show({
        ...current,
        error: incomplete ? "The connection ended before the review was complete." : current.error,
        ended: true,
      });
    }

    void read();
    return () => abort.abort();
  }, [id]);

  return state;
}
