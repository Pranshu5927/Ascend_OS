import type { Metadata } from "next";
import { Geist_Mono } from "next/font/google";
import { Providers } from "@/components/providers";
import "./globals.css";

const data = Geist_Mono({ variable: "--font-data", subsets: ["latin"], weight: ["400", "500", "600"] });

export const metadata: Metadata = {
  title: "Ascend OS",
  description: "Job applications, verified.",
};

const CONTRACT = `
THESIS: Every job is a column of measurements; the board ranks them by consider score and the agent's run is a barcode of its steps. Refuses the kanban of rounded cards.
OWN-WORLD: Pure #000 field, #fff ink, nothing between. One monospace face, two data sizes. Hairline bars encode scores, runs and salary points; state is filled, hollow, struck, dashed or inverted, never hue.
STORY: The owner sees which jobs deserve an application and why (readings, graders, sources), watches the agent work, opens a job, downloads the verified resume, logs the outcome.
FIRST VIEWPORT: Top rule: ASCEND OS, status counts, Refresh email, Add job. Below, the ranked board: rank, accession, company and role, four bar-meters, consider score, status mark, run barcode. Add job is the top-right action.
FORM: Datamatics Field (bolder hand, user's choice). Seed 4dfca50e.
FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
`;

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${data.variable} h-full antialiased`}>
      <body className="min-h-full">
        <div hidden dangerouslySetInnerHTML={{ __html: `<!--${CONTRACT}-->` }} />
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
