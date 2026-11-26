import { Suspense } from "react";
import { SkillsPage } from "@/features/growth/skills";

export default function Page() {
  return (
    <Suspense fallback={<p>正在加载成长记录…</p>}>
      <SkillsPage />
    </Suspense>
  );
}
