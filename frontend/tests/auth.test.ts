import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { checkAuth } from "../lib/auth";

const basic = (credentials: string) => `Basic ${Buffer.from(credentials).toString("base64")}`;

function status(authorization?: string): number | null {
  const headers: HeadersInit = authorization === undefined ? {} : { authorization };
  return checkAuth(new Request("http://localhost/", { headers }))?.status ?? null;
}

describe("checkAuth", () => {
  beforeEach(() => {
    vi.stubEnv("UI_PASSWORD", "pa:ss wörd");
    vi.stubEnv("API_TOKEN", "example-token");
  });
  afterEach(() => vi.unstubAllEnvs());

  it.each(["anyone", ""])("accepts the password with user name %j", (user) => {
    expect(status(basic(`${user}:pa:ss wörd`))).toBeNull();
  });

  it.each([
    undefined,
    "",
    "Basic ",
    "Basic !!!",
    basic("pa:ss wörd"),
    basic("user:wrong"),
    basic("user:"),
    basic("user:pa:ss wörd "),
    "Bearer example-token",
  ])("refuses %j", (authorization) => {
    expect(status(authorization)).toBe(401);
  });

  it.each(["UI_PASSWORD", "API_TOKEN"])("refuses everything without %s", (name) => {
    vi.stubEnv(name, "");
    expect(status(basic("user:pa:ss wörd"))).toBe(503);
    expect(status(basic("user:"))).toBe(503);
  });
});
