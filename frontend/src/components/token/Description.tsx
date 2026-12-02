/** Plain-text description in a collapsible section. Rendered as text, never as HTML. */
export function Description({ text }: { text: string | null | undefined }) {
  if (!text) return null;
  return (
    <details className="rounded-sm border border-line bg-raised px-4 py-2.5">
      <summary className="cursor-pointer text-[15px] select-none">About this token</summary>
      <p className="mt-2 max-w-[68ch] text-muted">{text}</p>
    </details>
  );
}
