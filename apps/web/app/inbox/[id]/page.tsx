import { Suspense } from "react";
import { InboxDetail } from "@/features/inbox/v2-review";
export default function Page() {
  return (
    <Suspense fallback={<p>正在读取原文…</p>}>
      <InboxDetail />
    </Suspense>
  );
}
