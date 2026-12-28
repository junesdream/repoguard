export const PRIMARY_BUTTON =
  "rounded-lg bg-zinc-900 px-4 py-2 font-medium text-white hover:bg-zinc-700 " +
  "disabled:cursor-not-allowed disabled:opacity-40 dark:bg-zinc-100 dark:text-zinc-900 " +
  "dark:hover:bg-zinc-300";

export function ErrorBox({ message, onReload }: { message: string; onReload?: boolean }) {
  return (
    <div
      role="alert"
      className="rounded-lg border border-red-300 bg-red-50 p-3 text-sm text-red-900 dark:border-red-900 dark:bg-red-950 dark:text-red-200"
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
