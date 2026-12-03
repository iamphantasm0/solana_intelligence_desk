import type { ReactNode } from "react";
import { Card, CardSkeleton } from "@/components/ui/Card";

type Props = {
  title: string;
  caption?: string;
  aside?: ReactNode;
  source?: ReactNode;
  footer?: ReactNode;
  children: ReactNode;
  className?: string;
};

/** A titled card with an optional muted caption under its content. */
export function Panel({ title, caption, aside, source, footer, children, className }: Props) {
  return (
    <Card title={title} aside={aside} source={source} footer={footer} className={className}>
      {children}
      {caption && <p className="mt-3 text-xs text-muted">{caption}</p>}
    </Card>
  );
}

export function PanelSkeleton({ title, rows = 5, className }: { title: string; rows?: number; className?: string }) {
  return <CardSkeleton title={title} rows={rows} className={className} />;
}
