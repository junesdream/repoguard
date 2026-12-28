export const PRIMARY_BUTTON =
  "rounded-lg bg-green-400 px-4 py-2 font-medium text-black hover:bg-green-300 " +
  "disabled:cursor-not-allowed disabled:bg-zinc-800 disabled:text-zinc-400";

// Faded when disabled. Put them on a black backing so the rain does not show through.
export const POST_BUTTON =
  "rounded-lg border border-green-500 bg-green-500 px-4 py-2 font-medium text-black " +
  "enabled:hover:bg-green-400 disabled:cursor-not-allowed disabled:opacity-50";

export const SKIP_BUTTON =
  "rounded-lg border border-blue-400 bg-linear-to-b from-blue-500 to-blue-600 px-4 py-2 font-medium text-white " +
  "shadow-[0_0_14px_rgba(59,130,246,0.6)] enabled:hover:brightness-110 " +
  "disabled:cursor-not-allowed disabled:opacity-60";

export function ErrorBox({ message, onReload }: { message: string; onReload?: boolean }) {
  return (
    <div
      role="alert"
      className="rounded-lg border border-red-900 bg-red-950 p-3 text-sm text-red-200"
    >
      <p className="break-words">{message}</p>
      {onReload && (
        <button
          type="button"
          onClick={() => window.location.reload()}
          className="mt-2 rounded-md border border-current px-3 py-1 font-medium"
        >
          Reload
        </button>
      )}
    </div>
  );
}
