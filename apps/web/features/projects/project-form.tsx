"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { Project, projectStates, priorities } from "@/lib/types";
import { Button } from "@/components/ui/button";
export function ProjectForm({
  project,
  onSaved,
  onCancel,
}: {
  project?: Project;
  onSaved: (p: Project) => void;
  onCancel: () => void;
}) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
    const form = new FormData(e.currentTarget);
    const body = {
      name: form.get("name"),
      description: form.get("description") || null,
      status: form.get("status"),
      priority: form.get("priority"),
      start_date: form.get("start_date") || null,
      due_date: form.get("due_date") || null,
    };
    try {
      const item = await api<Project>(
        project ? "/api/projects/" + project.id : "/api/projects",
        { method: project ? "PATCH" : "POST", body: JSON.stringify(body) },
      );
      onSaved(item);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <form onSubmit={submit} className="editor-form">
      <label>
        项目名称
        <input
          name="name"
          required
          maxLength={200}
          defaultValue={project?.name}
          placeholder="例如：完成试用期成长计划"
          autoFocus
        />
      </label>
      <label>
        项目描述
        <textarea
          name="description"
          rows={3}
          maxLength={10000}
          defaultValue={project?.description || ""}
          placeholder="描述目标、背景和期望结果"
        />
      </label>
      <div className="form-grid">
        <label>
          项目状态
          <select name="status" defaultValue={project?.status || "planning"}>
            {Object.entries(projectStates).map(([k, v]) => (
              <option value={k} key={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <label>
          优先级
          <select name="priority" defaultValue={project?.priority || "medium"}>
            {Object.entries(priorities).map(([k, v]) => (
              <option value={k} key={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <label>
          开始日期
          <input
            type="date"
            name="start_date"
            defaultValue={project?.start_date || ""}
          />
        </label>
        <label>
          截止日期
          <input
            type="date"
            name="due_date"
            defaultValue={project?.due_date || ""}
          />
        </label>
      </div>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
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
        <Button type="submit" disabled={busy}>
          {busy ? "正在保存…" : project ? "保存修改" : "创建项目"}
        </Button>
      </div>
    </form>
  );
}
