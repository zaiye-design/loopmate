import { Suspense } from "react";
import { FeedbackPage } from "@/features/growth/feedback";

export default function Page() {
  return (
    <Suspense fallback={<p>正在加载成长记录…</p>}>
      <FeedbackPage />
    </Suspense>
  );
}
