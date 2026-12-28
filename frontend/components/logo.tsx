/** The same mark as app/icon.svg. Change both together. */
export function Logo({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden className={className}>
      <path
        fill="#052e16"
        stroke="#4ade80"
        strokeWidth="2"
        strokeLinejoin="round"
        d="M16 2 4 6.500V15c0 7.500 5 12.500 12 15 7-2.500 12-7.500 12-15V6.500z"
      />
      <path
        fill="none"
        stroke="#bbf7d0"
        strokeWidth="2.500"
        strokeLinecap="round"
        strokeLinejoin="round"
        d="m13 11-4 4.500 4 4.500m6-9 4 4.500-4 4.500"
      />
    </svg>
  );
}
