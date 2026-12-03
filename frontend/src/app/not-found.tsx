import type { Metadata } from "next";
import { Message } from "@/components/ui/Message";

export const metadata: Metadata = { title: "Page not found" };

export default function NotFound() {
  return (
    <Message
      title="Page not found"
      body="There is no page at this address. Search for a token by name or mint in the header, or browse the tracked tokens."
    />
  );
}
