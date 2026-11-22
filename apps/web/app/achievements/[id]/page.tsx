import { Suspense } from "react";
import { AchievementDetail } from "@/features/achievements/achievement-detail";
export default function Page() {
  return (
    <Suspense fallback={<p>正在加载成果…</p>}>
      <AchievementDetail />
    </Suspense>
  );
}
