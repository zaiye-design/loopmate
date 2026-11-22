import { Suspense } from "react";
import { InboxDetail } from "@/features/inbox/inbox-detail";
export default function Page() {
  return (
    <Suspense fallback={<p>正在读取原文…</p>}>
      <InboxDetail />
    </Suspense>
  );
}
