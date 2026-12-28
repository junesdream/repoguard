import { Suspense } from "react";
import { ReviewApp } from "@/components/review-app";

export default function Home() {
  return (
    <main className="mx-auto max-w-3xl px-4 py-10">
      <h1 className="text-2xl font-semibold tracking-tight">RepoGuard</h1>
      <p className="mt-1 text-zinc-600 dark:text-zinc-400">
        Review a pull request. Nothing is posted before you approve it.
      </p>
      {/* useSearchParams needs a boundary for the static page */}
      <Suspense>
        <ReviewApp />
      </Suspense>
    </main>
  );
}
