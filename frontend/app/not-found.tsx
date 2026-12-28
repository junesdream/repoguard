/** Replaces the default page of Next.js, which brings its own colours. */
export default function NotFound() {
  return (
    <main className="mx-auto max-w-3xl px-4 py-10">
      <h1 className="w-fit rounded-lg bg-black py-1 pr-3 text-2xl font-semibold tracking-tight">
        Page not found
      </h1>
    </main>
  );
}
