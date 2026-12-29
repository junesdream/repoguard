import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { checkAuth } from "../lib/auth";

function status(): number | null {
  return checkAuth(new Request("http://localhost/"))?.status ?? null;
}

describe("checkAuth", () => {
  beforeEach(() => {
    vi.stubEnv("API_TOKEN", "example-token");
  });
  afterEach(() => vi.unstubAllEnvs());

  it("lets every request pass without a login", () => {
    expect(status()).toBeNull();
  });

  it.each([undefined, ""])("refuses everything without API_TOKEN (%j)", (token) => {
    vi.stubEnv("API_TOKEN", token);
    expect(status()).toBe(503);
  });
});
