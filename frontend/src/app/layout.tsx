import type { Metadata, Viewport } from "next";
import { IBM_Plex_Mono, Instrument_Sans, Instrument_Serif } from "next/font/google";
import { connection } from "next/server";
import "./globals.css";
import { Providers } from "@/components/Providers";
import { Header } from "@/components/layout/Header";
import { Footer } from "@/components/layout/Footer";

const sans = Instrument_Sans({
  variable: "--font-instrument-sans",
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  display: "swap",
});

const serif = Instrument_Serif({
  variable: "--font-instrument-serif",
  subsets: ["latin"],
  weight: "400",
  style: "normal",
  display: "swap",
});

const mono = IBM_Plex_Mono({
  variable: "--font-plex-mono",
  subsets: ["latin"],
  weight: ["400", "500"],
  display: "swap",
});

export const metadata: Metadata = {
  metadataBase: new URL(process.env.PUBLIC_BASE_URL ?? "https://sid.iamphantasm0.xyz"),
  title: {
    default: "Solana Intelligence Desk",
    template: "%s · Solana Intelligence Desk",
  },
  description:
    "What do a Solana token's numbers actually mean? Plain sentences from CoinGecko data, each with its evidence: volume against normal, who is trading, and what selling would return.",
};

export const viewport: Viewport = {
  themeColor: "#0d1217",
  colorScheme: "dark",
};

export default async function RootLayout({ children }: LayoutProps<"/">) {
  // A per-request CSP nonce only works with dynamic rendering (src/proxy.ts, docs: guides/content-security-policy).
  await connection();
  return (
    <html lang="en" className={`${sans.variable} ${serif.variable} ${mono.variable} h-full antialiased`}>
      <body className="flex min-h-full flex-col">
        <Providers>
          <Header />
          <main className="mx-auto w-full max-w-[1340px] flex-1 px-4 pb-6 sm:px-8">{children}</main>
          <Footer />
        </Providers>
      </body>
    </html>
  );
}
