"use client";
import { useState, useEffect } from "react";
import { api } from "@/lib/api";
import {
  Task,
  Project,
  PageData,
  taskStates,
  priorities,
  toInputTime,
  fromInputTime,
} from "@/lib/types";
import { Button } from "@/components/ui/button";
export function TaskForm({
  task,
  projectId,
  onSaved,
  onCancel,
}: {
  task?: Task;
  projectId?: string;
  onSaved: (task: Task) => void;
  onCancel: () => void;
}) {
  const [selectedProject, setSelectedProject] = useState(
    task?.project_id || projectId || "",
  );
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      const items: Project[] = [];
      let total = 1;
      while (items.length < total) {
        const page = await api<PageData<Project>>(
          "/api/projects?limit=100&offset=" + items.length,
          { signal: controller.signal },
        );
        items.push(...page.items);
        total = page.total;
        if (page.items.length === 0) break;
      }
      if (!controller.signal.aborted) {
        setProjects(items);
        setError("");
      }
    }
    void load().catch((e) => {
      if (!controller.signal.aborted) setError(e.message);
    });
    return () => controller.abort();
  }, [retry]);
  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
    const form = new FormData(e.currentTarget);
    const body = {
      title: form.get("title"),
      description: form.get("description") || null,
      status: form.get("status"),
      priority: form.get("priority"),
      project_id: form.get("project_id") || null,
      start_at: fromInputTime(String(form.get("start_at") || "")),
      due_at: fromInputTime(String(form.get("due_at") || "")),
    };
    try {
      onSaved(
        await api<Task>(task ? "/api/tasks/" + task.id : "/api/tasks", {
          method: task ? "PATCH" : "POST",
          body: JSON.stringify(body),
        }),
      );
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <form onSubmit={submit} className="editor-form">
      <label>
        任务标题
        <input
          name="title"
          required
          maxLength={200}
          defaultValue={task?.title}
          autoFocus
          placeholder="下一步，你想完成什么？"
        />
      </label>
      <label>
        任务描述
        <textarea
          name="description"
          rows={3}
          maxLength={10000}
          defaultValue={task?.description || ""}
          placeholder="补充背景、步骤或完成标准"
        />
      </label>
      <label>
        所属项目
        <select
          name="project_id"
          value={selectedProject}
          onChange={(e) => setSelectedProject(e.target.value)}
          disabled={!projects}
        >
          <option value="">独立任务（不关联项目）</option>
          {projects
            ?.filter(
              (p) => p.status !== "archived" || p.id === task?.project_id,
            )
            .map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
                {p.status === "archived" ? "（已归档）" : ""}
              </option>
            ))}
        </select>
      </label>
      <div className="form-grid">
        <label>
          任务状态
          <select name="status" defaultValue={task?.status || "todo"}>
            {Object.entries(taskStates).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <label>
          优先级
          <select name="priority" defaultValue={task?.priority || "medium"}>
            {Object.entries(priorities).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <label>
          开始时间
          <input
            type="datetime-local"
            name="start_at"
            defaultValue={toInputTime(task?.start_at || null)}
          />
        </label>
        <label>
          截止时间
          <input
            type="datetime-local"
            name="due_at"
            defaultValue={toInputTime(task?.due_at || null)}
          />
        </label>
      </div>
      <p className="small muted">日期时间使用北京时间（Asia/Shanghai）。</p>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {!projects && (
        <Button
          type="button"
          variant="outline"
          onClick={() => setRetry((v) => v + 1)}
        >
          重新加载项目
        </Button>
      )}
      <div className="form-actions">
        <Button
          variant="outline"
          type="button"
          disabled={busy}
          onClick={onCancel}
        >
          取消
        </Button>
        <Button type="submit" disabled={busy || !projects}>
          {busy ? "正在保存…" : task ? "保存修改" : "创建任务"}
        </Button>
      </div>
    </form>
  );
}
