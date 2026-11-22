"use client";
import Link from "next/link";
import { useResource } from "@/lib/use-resource";
import { PageData } from "@/lib/types";
import { AchievementRecord, states } from "./types";
import { Empty, ResourceState } from "@/components/shared/work-ui";
export function ProjectAchievements({ projectId }: { projectId: string }) {
  const { data, error, refresh } = useResource<PageData<AchievementRecord>>(
    "/api/achievements?project_id=" + projectId + "&limit=6",
  );
  return (
    <section className="panel">
      <div className="section-heading">
        <h2>相关成果</h2>
        <Link href={"/achievements?project_id=" + projectId}>查看全部 ↗</Link>
      </div>
      {!data ? (
        <ResourceState error={error} retry={refresh} />
      ) : data.items.length ? (
        data.items.map((a) => (
          <Link
            key={a.id}
            href={"/achievements/" + a.id}
            className="achievement-row"
          >
            <div className="spread">
              <strong>{a.title}</strong>
              <span className="badge">{states[a.status]}</span>
            </div>
            <p>{a.description || "暂无描述"}</p>
          </Link>
        ))
      ) : (
        <Empty
          text="还没有关联成果"
          hint="完成真实交付后，可从已完成任务主动创建成果。"
        />
      )}
    </section>
  );
}
