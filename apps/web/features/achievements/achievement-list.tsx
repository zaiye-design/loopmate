"use client";
import Link from "next/link";
import { useState } from "react";
import { useSearchParams, useRouter } from "next/navigation";
import { Plus, Award } from "lucide-react";
import { useResource } from "@/lib/use-resource";
import { PageData, formatTime } from "@/lib/types";
import {
  PageHeading,
  ResourceState,
  Empty,
  Pagination,
} from "@/components/shared/work-ui";
import { Button } from "@/components/ui/button";
import { Modal } from "@/components/shared/modal";
import { AchievementForm } from "./achievement-form";
import { AchievementRecord, states } from "./types";
export function AchievementList() {
  const params = useSearchParams(),
    router = useRouter();
  const [q, setQ] = useState(""),
    [status, setStatus] = useState(""),
    [tag, setTag] = useState(""),
    [offset, setOffset] = useState(0),
    [create, setCreate] = useState(false);
  const query = new URLSearchParams({ q, limit: "20", offset: String(offset) });
  if (status) query.set("status", status);
  if (tag) query.set("tag", tag);
  if (params.get("project_id"))
    query.set("project_id", params.get("project_id")!);
  const { data, error, refresh } = useResource<PageData<AchievementRecord>>(
    "/api/achievements?" + query,
  );
  const open = create || params.get("create") === "1";
  function close() {
    setCreate(false);
    if (params.get("create")) router.replace("/achievements");
  }
  return (
    <>
      <PageHeading
        eyebrow="ACHIEVEMENT VAULT"
        title="成果档案"
        description="把真实交付沉淀下来，让你的贡献有据可循。"
        action={
          <Button onClick={() => setCreate(true)}>
            <Plus size={16} />
            新建成果
          </Button>
        }
      />
      <div className="dashboard-banner">
        <span>
          <Award size={18} />
        </span>
        <div>记录真实贡献 · 关联工作背景 · 留存交付证据</div>
      </div>
      <div className="toolbar">
        <label className="search-field">
          搜索成果
          <input
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setOffset(0);
            }}
            placeholder="搜索名称或描述"
          />
        </label>
        <label>
          成果状态
          <select
            value={status}
            onChange={(e) => {
              setStatus(e.target.value);
              setOffset(0);
            }}
          >
            <option value="">未归档成果</option>
            {Object.entries(states).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <label>
          能力标签
          <input
            value={tag}
            onChange={(e) => {
              setTag(e.target.value);
              setOffset(0);
            }}
            placeholder="按标签精确筛选"
          />
        </label>
      </div>
      {!data ? (
        <ResourceState error={error} retry={refresh} />
      ) : (
        <>
          {data.items.length ? (
            <div className="project-grid">
              {data.items.map((a) => (
                <Link
                  className="project-card achievement-card"
                  href={"/achievements/" + a.id}
                  key={a.id}
                >
                  <div className="spread">
                    <span className="folder-icon">
                      <Award size={20} />
                    </span>
                    <span className={"badge " + a.status}>
                      {states[a.status]}
                    </span>
                  </div>
                  <h3>{a.title}</h3>
                  <p>{a.description || a.result || "暂无描述"}</p>
                  <div className="tag-list">
                    {a.tags.map((t) => (
                      <span className="badge" key={t}>
                        {t}
                      </span>
                    ))}
                  </div>
                  <div className="spread small muted">
                    <span>{a.achievement_type}</span>
                    <span>{formatTime(a.completed_at || a.created_at)}</span>
                  </div>
                </Link>
              ))}
            </div>
          ) : (
            <div className="panel">
              <Empty
                text="从第一份真实成果开始"
                hint="记录你实际完成的交付，补充相关任务和证据附件。"
              />
              <div className="empty-action">
                <Button onClick={() => setCreate(true)}>创建第一份成果</Button>
              </div>
            </div>
          )}
          <Pagination offset={offset} total={data.total} onChange={setOffset} />
        </>
      )}
      {open && (
        <Modal title="新建成果" onClose={close}>
          <AchievementForm
            taskId={params.get("task_id") || undefined}
            onCancel={close}
            onSaved={(a) => router.push("/achievements/" + a.id)}
          />
        </Modal>
      )}
    </>
  );
}
