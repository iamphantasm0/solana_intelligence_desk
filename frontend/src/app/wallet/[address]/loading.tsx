import { CardSkeleton } from "@/components/ui/Card";

export default function Loading() {
  return (
    <div className="mt-11 space-y-3">
      <CardSkeleton title="Wallet" rows={2} />
      <CardSkeleton title="Behaviour in this window" rows={3} />
      <CardSkeleton title="Recent trades" rows={5} />
    </div>
  );
}
