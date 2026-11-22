"use client";
import { ProjectAchievements } from "@/features/achievements/project-achievements";
import { useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { useResource } from "@/lib/use-resource";
import { Project, Task, PageData } from "@/lib/types";
import { Button } from "@/components/ui/button";
import {
  PageHeading,
  Badge,
  ResourceState,
  TaskRows,
  Pagination,
} from "@/components/shared/work-ui";
import { Modal } from "@/components/shared/modal";
import { ProjectForm } from "./project-form";
import { TaskForm } from "@/features/tasks/task-form";
export function ProjectDetail() {
  const { id } = useParams<{ id: string }>();
  const [offset, setOffset] = useState(0);
  const project = useResource<Project>("/api/projects/" + id);
  const tasks = useResource<PageData<Task>>(
    "/api/tasks?project_id=" + id + "&limit=20&offset=" + offset,
  );
  const [edit, setEdit] = useState(false);
  const [create, setCreate] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  if (!project.data)
    return <ResourceState error={project.error} retry={project.refresh} />;
  const p = project.data;
  function refresh() {
    project.refresh();
    tasks.refresh();
  }
  async function archive() {
    if (!window.confirm("归档这个项目？关联任务将保留，项目可通过编辑恢复。"))
      return;
    setBusy(true);
    setError("");
    try {
      await api("/api/projects/" + id, { method: "DELETE" });
      refresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <Link className="back-link" href="/projects">
        ← 返回项目列表
      </Link>
      <PageHeading
        eyebrow="PROJECT OVERVIEW"
        title={p.name}
        description="聚焦目标，稳步推进。"
        action={
          <div className="actions">
            <Button variant="outline" onClick={() => setEdit(true)}>
              编辑项目
            </Button>
            {p.status !== "archived" && (
              <Button variant="outline" disabled={busy} onClick={archive}>
                归档项目
              </Button>
            )}
          </div>
        }
      />
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="detail-grid">
        <section className="panel">
          <h2>项目概况</h2>
          <p className="description">{p.description || "暂无项目描述"}</p>
          <div className="detail-meta">
            <div>
              <small>状态</small>
              <Badge kind="project" value={p.status} />
            </div>
            <div>
              <small>优先级</small>
              <Badge kind="priority" value={p.priority} />
            </div>
            <div>
              <small>开始日期</small>
              {p.start_date || "未设置"}
            </div>
            <div>
              <small>截止日期</small>
              {p.due_date || "未设置"}
            </div>
          </div>
        </section>
        <section className="panel progress-panel">
          <p className="eyebrow">PROJECT PROGRESS</p>
          <strong>
            {p.progress}
            <span>%</span>
          </strong>
          <progress max={100} value={p.progress} />
          <p className="muted">
            已完成 {p.completed_count} / {p.task_count} 项任务
          </p>
          <small>已取消的任务不计入进度</small>
        </section>
      </div>
      <section className="panel">
        <div className="section-heading">
          <h2>关联任务</h2>
          {p.status !== "archived" && (
            <Button onClick={() => setCreate(true)}>新建任务</Button>
          )}
        </div>
        {tasks.data ? (
          <>
            <TaskRows items={tasks.data.items} />
            <Pagination
              offset={offset}
              total={tasks.data.total}
              onChange={setOffset}
            />
          </>
        ) : (
          <ResourceState error={tasks.error} retry={tasks.refresh} />
        )}
      </section>
      <ProjectAchievements projectId={id} />
      {edit && (
        <Modal title="编辑项目" onClose={() => setEdit(false)}>
          <ProjectForm
            project={p}
            onSaved={() => {
              setEdit(false);
              refresh();
            }}
            onCancel={() => setEdit(false)}
          />
        </Modal>
      )}
      {create && (
        <Modal title="新建任务" onClose={() => setCreate(false)}>
          <TaskForm
            projectId={id}
            onSaved={() => {
              setCreate(false);
              refresh();
            }}
            onCancel={() => setCreate(false)}
          />
        </Modal>
      )}
    </>
  );
}
