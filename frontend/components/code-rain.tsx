"use client";

import { useEffect, useRef } from "react";

const GLYPHS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789{}[]()<>/;=+*#$_&|";
const FRAME_MS = 1000 / 12;
const CELL = 18; // row height in CSS pixels
const COLUMN = 28; // wider than a glyph, so the rain is not dense
const TRAIL = 10;

type Drop = { row: number; speed: number; trail: string[] };

const glyph = () => GLYPHS[Math.floor(Math.random() * GLYPHS.length)];

// A negative row lets the drop wait above the screen.
const drop = (row: number): Drop => ({ row, speed: 0.2 + Math.random() * 0.3, trail: [] });

/** Decoration behind the page. Nothing is drawn if the person prefers reduced motion. */
export function CodeRain() {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    const context = canvas?.getContext("2d");
    if (!canvas || !context) return;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    let drops: Drop[] = [];
    let ratio = 0;
    let width = 0;
    let height = 0;
    let timer: number | undefined;

    function resize() {
      ratio = window.devicePixelRatio || 1;
      width = canvas!.clientWidth;
      height = canvas!.clientHeight;
      canvas!.width = Math.round(width * ratio);
      canvas!.height = Math.round(height * ratio);
      // Setting the size resets the context.
      context!.setTransform(ratio, 0, 0, ratio, 0, 0);
      context!.font = "14px ui-monospace, SFMono-Regular, Menlo, monospace";
      context!.fillStyle = "#22c55e";
      // Keep the running drops: a phone resizes when its address bar moves.
      const columns = Math.ceil(width / COLUMN);
      const rows = height / CELL;
      drops = Array.from(
        { length: columns },
        (_, i) => drops[i] ?? drop(Math.random() * rows * 2 - rows),
      );
    }

    function draw() {
      if (ratio !== (window.devicePixelRatio || 1)) resize(); // moved to another screen
      context!.clearRect(0, 0, width, height);
      drops.forEach((current, column) => {
        const before = Math.floor(current.row);
        current.row += current.speed;
        const head = Math.floor(current.row);
        if (head !== before && head >= 0) {
          current.trail.unshift(glyph());
          if (current.trail.length > TRAIL) current.trail.pop();
        }
        current.trail.forEach((character, i) => {
          context!.globalAlpha = 0.22 * (1 - i / TRAIL);
          context!.fillText(character, column * COLUMN, (head - i) * CELL);
        });
        if ((head - TRAIL) * CELL > height) drops[column] = drop(-Math.random() * 30);
      });
    }

    function stop() {
      window.clearInterval(timer);
      timer = undefined;
    }

    function update() {
      stop();
      if (reducedMotion.matches) context!.clearRect(0, 0, width, height);
      else if (!document.hidden) timer = window.setInterval(draw, FRAME_MS);
    }

    resize();
    update();
    window.addEventListener("resize", resize);
    document.addEventListener("visibilitychange", update);
    reducedMotion.addEventListener("change", update);
    return () => {
      stop();
      window.removeEventListener("resize", resize);
      document.removeEventListener("visibilitychange", update);
      reducedMotion.removeEventListener("change", update);
    };
  }, []);

  return (
    <canvas ref={ref} aria-hidden className="pointer-events-none fixed inset-0 -z-10 h-full w-full" />
  );
}
