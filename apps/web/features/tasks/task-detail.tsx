"use client";
import { useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { useResource } from "@/lib/use-resource";
import { Task, formatTime, taskStates } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { PageHeading, Badge, ResourceState } from "@/components/shared/work-ui";
import { Modal } from "@/components/shared/modal";
import { TaskForm } from "./task-form";
type Event = {
  id: string;
  event_type: string;
  created_at: string;
  new_value: Task | null;
};
export function TaskDetail() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const item = useResource<Task & { source?: { id: string; quote: string; batch_id?: string; deadline_status?: string } }>(
    "/api/tasks/" + id,
  );
  const events = useResource<Event[]>("/api/tasks/" + id + "/events");
  const [edit, setEdit] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  if (!item.data)
    return <ResourceState error={item.error} retry={item.refresh} />;
  const task = item.data;
  function refresh() {
    item.refresh();
    events.refresh();
  }
  async function action(remove: boolean) {
    if (remove && !window.confirm("确定删除这项任务？此操作不可撤销。")) return;
    setBusy(true);
    setError("");
    try {
      await api("/api/tasks/" + id, {
        method: remove ? "DELETE" : "PATCH",
        ...(remove
          ? {}
          : {
              body: JSON.stringify({
                status: task.status === "done" ? "todo" : "done",
              }),
            }),
      });
      if (remove) router.push("/tasks");
      else refresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <Link className="back-link" href="/tasks">
        ← 返回任务列表
      </Link>
      <PageHeading
        eyebrow="TASK DETAIL"
        title={task.title}
        description="明确下一步，留下行动的记录。"
        action={
          <div className="actions">
            {task.status === "done" && (
              <Link
                className="text-link"
                href={"/achievements?create=1&task_id=" + task.id}
              >
                创建成果
              </Link>
            )}
            <Button variant="outline" onClick={() => setEdit(true)}>
              编辑任务
            </Button>
            <Button disabled={busy} onClick={() => action(false)}>
              {task.status === "done" ? "重新打开" : "完成任务"}
            </Button>
          </div>
        }
      />
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <section className="panel">
        <div className="detail-meta">
          <div>
            <small>状态</small>
            <Badge value={task.status} />
          </div>
          <div>
            <small>优先级</small>
            <Badge value={task.priority} kind="priority" />
          </div>
          <div>
            <small>开始时间</small>
            {formatTime(task.start_at)}
          </div>
          <div>
            <small>截止时间</small>
            {formatTime(task.due_at)}
          </div>
          <div>
            <small>所属项目</small>
            {task.project_id ? (
              <Link className="text-link" href={"/projects/" + task.project_id}>
                查看关联项目 ↗
              </Link>
            ) : (
              "独立任务"
            )}
          </div>
          {task.completed_at && (
            <div>
              <small>完成时间</small>
              {formatTime(task.completed_at)}
            </div>
          )}
        </div>
        <h2>任务描述</h2>
        {task.source && (
          <aside>
            <blockquote>{task.source.quote}</blockquote>
            {task.source.deadline_status === "deferred" && <p>日期归属已确认，具体时刻待补充。</p>}
            <Link className="text-link" href={"/inbox/" + task.source.id + (task.source.batch_id ? "?batch=" + task.source.batch_id : "")}>
              查看收件箱原文
            </Link>
          </aside>
        )}
        <p className="description">
          {task.description || "暂无描述，可通过编辑补充工作背景和完成标准。"}
        </p>
      </section>
      <section className="panel">
        <h2>活动记录</h2>
        {events.data ? (
          <div className="timeline">
            {events.data.map((event) => (
              <div key={event.id}>
                <span className="timeline-dot" />
                <div>
                  <strong>
                    {event.event_type === "create"
                      ? "创建了任务"
                      : "更新了任务"}
                    {event.new_value
                      ? " · " + taskStates[event.new_value.status]
                      : ""}
                  </strong>
                  <small>{formatTime(event.created_at)}</small>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <ResourceState error={events.error} retry={events.refresh} />
        )}
      </section>
      <Button
        variant="destructive"
        disabled={busy}
        onClick={() => action(true)}
      >
        删除任务
      </Button>
      {edit && (
        <Modal title="编辑任务" onClose={() => setEdit(false)}>
          <TaskForm
            task={task}
            onSaved={() => {
              setEdit(false);
              refresh();
            }}
            onCancel={() => setEdit(false)}
          />
        </Modal>
      )}
    </>
  );
}
