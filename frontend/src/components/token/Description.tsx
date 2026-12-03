import { cardClass } from "@/components/ui/Card";

/** Plain-text description in a collapsible section. Rendered as text, never as HTML. */
export function Description({ text }: { text: string | null | undefined }) {
  if (!text) return null;
  return (
    <details className={`${cardClass} group px-[18px] py-3.5`}>
      <summary className="w-fit cursor-pointer rounded-sm text-[15px] font-semibold select-none">About this token</summary>
      <p className="mt-2 max-w-[72ch] text-muted">{text}</p>
    </details>
  );
}
