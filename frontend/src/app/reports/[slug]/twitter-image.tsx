import { OG_SIZE, reportOgImage } from "@/lib/report-og-image";

export const alt = "SID research report";
export const size = OG_SIZE;
export const contentType = "image/png";

export default async function Image({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return reportOgImage(slug);
}
