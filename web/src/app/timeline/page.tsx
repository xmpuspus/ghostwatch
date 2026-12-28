import type { Metadata } from "next";
import { Suspense } from "react";
import ContractTimeline from "@/components/timeline/ContractTimeline";
import "./timeline.css";

export const metadata: Metadata = {
  title: "Infrastructure Time Machine | Tulay Pinoy",
  description: "Read a public infrastructure contract alongside satellite observations and dated flood evidence.",
};

export default function TimelinePage() {
  return (
    <div className="ct-page">
      <Suspense fallback={<p role="status">Loading contract timeline…</p>}>
        <ContractTimeline />
      </Suspense>
    </div>
  );
}
