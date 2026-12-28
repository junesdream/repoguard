import { expect, it } from "vitest";
import { isReviewId } from "../lib/review-id";

it("accepts 32 hex characters", () => {
  expect(isReviewId("0123456789abcdef0123456789abcdef")).toBe(true);
});

it.each([
  "",
  "a".repeat(31),
  "a".repeat(33),
  "g".repeat(32),
  "A".repeat(32),
  `${"a".repeat(32)}\n`,
  "../".repeat(10) + "aa",
])("refuses %j", (value) => {
  expect(isReviewId(value)).toBe(false);
});
