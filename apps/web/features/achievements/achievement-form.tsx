"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import {
  Project,
  Task,
  PageData,
  fromInputTime,
  toInputTime,
} from "@/lib/types";
import { Button } from "@/components/ui/button";
import { AchievementRecord, states } from "./types";
export function AchievementForm({
  item,
  taskId,
  onSaved,
  onCancel,
}: {
  item?: AchievementRecord;
  taskId?: string;
  onSaved: (a: AchievementRecord) => void;
  onCancel: () => void;
}) {
  const [projects, setProjects] = useState<Project[]>([]),
    [tasks, setTasks] = useState<Task[]>([]),
    [ready, setReady] = useState(false),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [retry, setRetry] = useState(0);
  const [selected, setSelected] = useState<string[]>(
      item?.task_ids || (taskId ? [taskId] : []),
    ),
    [projectId, setProjectId] = useState(item?.project_id || "");
  useEffect(() => {
    let alive = true;
    async function all<T>(path: string) {
      let rows: T[] = [];
      let total = 1;
      while (rows.length < total) {
        const p = await api<PageData<T>>(
          path + "?limit=100&offset=" + rows.length,
        );
        rows = rows.concat(p.items);
        total = p.total;
        if (!p.items.length) break;
      }
      return rows;
    }
    Promise.all([all<Project>("/api/projects"), all<Task>("/api/tasks")])
      .then(([p, t]) => {
        if (alive) {
          setProjects(p);
          setTasks(t);
          setReady(true);
          setError("");
          if (taskId && !item) {
            const source = t.find((x) => x.id === taskId);
            setProjectId(source?.project_id || "");
          }
        }
      })
      .catch((e) => {
        if (alive) setError(e.message);
      });
    return () => {
      alive = false;
    };
  }, [taskId, item, retry]);
  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
    const fd = new FormData(e.currentTarget);
    const data: Record<string, unknown> = {
      project_id: projectId || null,
      task_ids: selected,
      tags: String(fd.get("tags") || "")
        .split(/[,，]/)
        .map((x) => x.trim())
        .filter(Boolean),
      completed_at: fromInputTime(String(fd.get("completed_at") || "")),
    };
    for (const k of [
      "title",
      "description",
      "achievement_type",
      "status",
      "situation",
      "responsibility",
      "action",
      "result",
      "impact_summary",
    ])
      data[k] = fd.get(k) || null;
    try {
      onSaved(
        await api<AchievementRecord>(
          item ? "/api/achievements/" + item.id : "/api/achievements",
          { method: item ? "PATCH" : "POST", body: JSON.stringify(data) },
        ),
      );
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="editor-form" onSubmit={submit}>
      <p className="notice">
        成果是你实际交付的工作。完成任务不会自动确认成果，请核对后主动选择“已确认”。
      </p>
      <label>
        成果名称
        <input
          name="title"
          required
          maxLength={200}
          defaultValue={
            item?.title || tasks.find((t) => t.id === taskId)?.title || ""
          }
        />
      </label>
      <label>
        成果描述
        <textarea
          name="description"
          maxLength={10000}
          rows={3}
          defaultValue={item?.description || ""}
        />
      </label>
      <div className="form-grid">
        <label>
          成果状态
          <select name="status" defaultValue={item?.status || "draft"}>
            {Object.entries(states).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <label>
          成果类型
          <input
            name="achievement_type"
            required
            maxLength={50}
            defaultValue={item?.achievement_type || "工作交付"}
            list="achievement-types"
          />
          <datalist id="achievement-types">
            <option value="工作交付" />
            <option value="项目里程碑" />
            <option value="流程改进" />
            <option value="学习实践" />
          </datalist>
        </label>
        <label>
          完成时间
          <input
            type="datetime-local"
            name="completed_at"
            defaultValue={toInputTime(item?.completed_at || null)}
          />
        </label>
        <label>
          所属项目
          <select
            value={projectId}
            onChange={(e) => setProjectId(e.target.value)}
            disabled={!ready}
          >
            <option value="">不关联项目</option>
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
      </div>
      <label>
        能力标签
        <input
          name="tags"
          defaultValue={item?.tags.join("，")}
          placeholder="用逗号分隔，如：沟通协作，数据分析"
        />
      </label>
      <fieldset className="task-picker">
        <legend>关联任务（可多选）</legend>
        {tasks.length ? (
          tasks.map((t) => (
            <label key={t.id}>
              <input
                type="checkbox"
                checked={selected.includes(t.id)}
                onChange={(e) =>
                  setSelected(
                    e.target.checked
                      ? [...selected, t.id]
                      : selected.filter((id) => id !== t.id),
                  )
                }
              />
              {t.title}
              {t.status === "done" ? " · 已完成" : ""}
            </label>
          ))
        ) : (
          <p className="muted">
            {ready ? "暂无任务，也可以创建独立成果" : "正在读取任务…"}
          </p>
        )}
      </fieldset>
      <details>
        <summary>补充工作背景与真实贡献（STAR）</summary>
        <div className="editor-form">
          {[
            ["situation", "工作背景"],
            ["responsibility", "我的职责"],
            ["action", "实际行动"],
            ["result", "可验证结果"],
            ["impact_summary", "影响描述"],
          ].map(([key, label]) => (
            <label key={key}>
              {label}
              <textarea
                name={key}
                rows={2}
                maxLength={10000}
                defaultValue={String(
                  item?.[key as keyof AchievementRecord] || "",
                )}
              />
            </label>
          ))}
        </div>
      </details>
      <p className="small muted">
        完成时间使用北京时间。确认表示由你核对内容，并不代表系统已独立验证。
      </p>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {!ready && (
        <Button
          type="button"
          variant="outline"
          onClick={() => setRetry((n) => n + 1)}
        >
          重新加载关联数据
        </Button>
      )}
      <div className="form-actions">
        <Button
          type="button"
          variant="outline"
          disabled={busy}
          onClick={onCancel}
        >
          取消
        </Button>
        <Button type="submit" disabled={busy || !ready}>
          {busy ? "正在保存…" : item ? "保存成果" : "创建成果"}
        </Button>
      </div>
    </form>
  );
}
