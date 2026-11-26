import { Suspense } from "react";
import { ReportsPage } from "@/features/growth/reports";

export default function Page() {
  return (
    <Suspense fallback={<p>正在加载成长记录…</p>}>
      <ReportsPage />
    </Suspense>
  );
}
