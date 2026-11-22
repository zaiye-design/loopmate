import { Suspense } from "react";
import { AchievementList } from "@/features/achievements/achievement-list";
export default function Page() {
  return (
    <Suspense fallback={<p>正在打开成果档案…</p>}>
      <AchievementList />
    </Suspense>
  );
}
