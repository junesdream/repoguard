import { Suspense } from "react";
import { ReviewApp } from "@/components/review-app";

export default function Home() {
  return (
    <main className="mx-auto max-w-3xl px-4 py-10">
      {/* Solid background: the rain must not show through text */}
      <div className="w-fit rounded-lg bg-black py-1 pr-3">
        <h1 className="text-2xl font-semibold tracking-tight">Review a pull request</h1>
        <p className="mt-1 text-zinc-400">Nothing is posted before you approve it.</p>
      </div>
      {/* useSearchParams needs a boundary for the static page */}
      <Suspense>
        <ReviewApp />
      </Suspense>
    </main>
  );
}
