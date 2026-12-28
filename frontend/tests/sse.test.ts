import { describe, expect, it } from "vitest";
import { createSseParser } from "../lib/sse";

const STREAM =
  'event: progress\ndata: {"node":"fetch_pr"}\n\n: ping\n\nevent: done\ndata: {"review_url":null}\n\n';
const EVENTS = [
  { event: "progress", data: '{"node":"fetch_pr"}' },
  { event: "done", data: '{"review_url":null}' },
];

describe("createSseParser", () => {
  it("reads events and ignores comments", () => {
    expect(createSseParser()(STREAM)).toEqual(EVENTS);
  });

  it.each(["\n", "\r\n", "\r"])("handles chunks split anywhere, line end %j", (end) => {
    const stream = STREAM.replaceAll("\n", end) + ": last\n";
    for (let cut = 0; cut <= stream.length; cut++) {
      const parse = createSseParser();
      const events = [...parse(stream.slice(0, cut)), ...parse(stream.slice(cut))];
      expect(events).toEqual(EVENTS);
    }
  });

  it("handles one character at a time", () => {
    const parse = createSseParser();
    expect([...STREAM].flatMap(parse)).toEqual(EVENTS);
  });

  it("joins several data lines", () => {
    expect(createSseParser()("data: a\ndata:b\n\n")).toEqual([{ event: "message", data: "a\nb" }]);
  });

  it("drops an event that was not finished", () => {
    expect(createSseParser()("event: findings\ndata: {}\n")).toEqual([]);
  });
});
