/** Thumb up (green) or down (red). Drawn, not an emoji: emoji thumbs are always yellow. */
export default function Thumb({ up }: { up: boolean }) {
  return (
    <svg className={`thumb ${up ? "up" : "down"}`} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
      <path
        transform={up ? undefined : "matrix(1 0 0 -1 0 24)"}
        d="M1 21h4V9H1v12zm22-11a2 2 0 0 0-2-2h-6.3l.95-4.57.03-.32c0-.41-.17-.79-.44-1.06L14.17 1 7.6 7.6C7.2 7.95 7 8.45 7 9v10a2 2 0 0 0 2 2h9c.83 0 1.54-.5 1.84-1.22l3.02-7.05c.09-.23.14-.47.14-.73v-2z"
      />
    </svg>
  );
}
