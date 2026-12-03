"use client";

import Link from "next/link";
import { useEffect } from "react";
import { Message, buttonClass } from "@/components/ui/Message";

export default function Error({ error, retry }: { error: unknown; retry: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);
  return (
    <Message
      title="This page didn't load"
      body="Something failed while building this page. Try again, or go back to the overview."
      action={
        <>
          <button type="button" onClick={() => retry()} className={buttonClass("primary")}>
            Try again
          </button>
          <Link href="/" className={`${buttonClass("secondary")} h-[38px]`}>
            Back to overview
          </Link>
        </>
      }
    />
  );
}
