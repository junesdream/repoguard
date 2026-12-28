/** The backend creates ids with uuid4().hex. Nothing else may become part of its URLs. */
export function isReviewId(value: string): boolean {
  return /^[0-9a-f]{32}$/.test(value);
}
