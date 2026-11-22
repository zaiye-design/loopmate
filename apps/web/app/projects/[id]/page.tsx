import { Suspense } from "react";
import { ProjectDetail } from "@/features/projects/project-detail";
export default function Page() {
  return (
    <Suspense fallback={<p>加载项目…</p>}>
      <ProjectDetail />
    </Suspense>
  );
}
