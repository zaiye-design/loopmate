import { Suspense } from "react";
import { TaskDetail } from "@/features/tasks/task-detail";
export default function Page() {
  return (
    <Suspense fallback={<p>加载任务…</p>}>
      <TaskDetail />
    </Suspense>
  );
}
