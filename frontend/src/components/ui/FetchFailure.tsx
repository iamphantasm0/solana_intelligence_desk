import { Message, buttonClass } from "@/components/ui/Message";

type Subject = "wallet" | "token" | "pool";

/**
 * Full-page message for a failed backend fetch (anything but 404/422).
 * 429 means the visitor opened many pages at once; everything else is an upstream failure.
 * "Try again" is a plain link to the same URL, so no client JS is needed.
 */
export function FetchFailure({ status, subject, href }: { status: number; subject: Subject; href: string }) {
  const retry = (
    <a href={href} className={buttonClass("primary")}>
      Try again
    </a>
  );
  if (status === 429) {
    return (
      <Message
        title="Too many pages at once"
        body="You've opened a lot of pages in the last minute. Wait a moment, then try again."
        action={retry}
      />
    );
  }
  return (
    <Message
      title={`${subject[0].toUpperCase()}${subject.slice(1)} data unavailable right now`}
      body={`CoinGecko didn't return this ${subject}'s data just now. Try again in a minute.`}
      action={retry}
    />
  );
}
