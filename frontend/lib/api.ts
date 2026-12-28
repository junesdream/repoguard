/** What the backend sends, and how the page talks to the route handlers. */

export const STEPS = ["fetch_pr", "load_rules", "run_scanners", "review_agent", "verify"];

export type Finding = {
  index: number;
  verified: boolean;
  problems: string[];
  file: string;
  line: number;
  category: string;
  severity: string;
  reason: string;
  code_quote: string;
  source: string;
  rule_quote: string | null;
};

export type Findings = {
  findings: Finding[];
  skipped_files: string[];
  failed_files: string[];
  missing_files: string[];
};

/** The "detail" of an error answer of the backend or of a route handler. */
export async function errorDetail(response: Response): Promise<string> {
  try {
    const { detail } = await response.json();
    if (typeof detail === "string") return detail;
  } catch {
    // not JSON
  }
  return `Request failed (status ${response.status})`;
}
