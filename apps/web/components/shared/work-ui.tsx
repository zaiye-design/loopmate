import Link from "next/link";
import { Inbox, ArrowUpRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Project,
  Task,
  priorities,
  projectStates,
  taskStates,
  formatTime,
} from "@/lib/types";
export function PageHeading({
  eyebrow,
  title,
  description,
  action,
}: {
  eyebrow: string;
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="page-heading">
      <div>
        <p className="eyebrow">{eyebrow}</p>
        <h1>{title}</h1>
        <p className="muted">{description}</p>
      </div>
      {action}
    </div>
  );
}
export function Empty({
  text = "这里还没有记录",
  hint = "从一件小事开始，慢慢积累。",
}: {
  text?: string;
  hint?: string;
}) {
  return (
    <div className="empty">
      <Inbox size={28} />
      <strong>{text}</strong>
      <p>{hint}</p>
    </div>
  );
}
export function ResourceState({
  error,
  retry,
}: {
  error?: string;
  retry: () => void;
}) {
  return error ? (
    <div className="panel error-state">
      <p role="alert">{error}</p>
      <Button variant="outline" onClick={retry}>
        重试
      </Button>
    </div>
  ) : (
    <div className="panel loading" role="status">
      正在加载真实记录…
    </div>
  );
}
export function Badge({
  value,
  kind = "task",
}: {
  value: string;
  kind?: "task" | "project" | "priority";
}) {
  return (
    <span className={`badge ${value}`}>
      {(kind === "priority"
        ? priorities
        : kind === "project"
          ? projectStates
          : taskStates)[value] || value}
    </span>
  );
}
export function TaskRows({ items }: { items: Task[] }) {
  return items.length ? (
    <div className="task-rows">
      {items.map((task) => (
        <Link href={`/tasks/${task.id}`} key={task.id} className="task-row">
          <span
            className={`task-check ${task.status === "done" ? "checked" : ""}`}
          >
            {task.status === "done" ? "✓" : ""}
          </span>
          <div>
            <strong>{task.title}</strong>
            <small>{formatTime(task.due_at)}</small>
          </div>
          <Badge value={task.status} />
          <ArrowUpRight size={15} />
        </Link>
      ))}
    </div>
  ) : (
    <Empty text="暂无事项" />
  );
}
export function ProjectCard({ project }: { project: Project }) {
  return (
    <Link className="project-card" href={`/projects/${project.id}`}>
      <div className="spread">
        <span className="folder-icon">▧</span>
        <Badge kind="project" value={project.status} />
      </div>
      <h3>{project.name}</h3>
      <p>{project.description || "为这个项目补充一个清晰的目标。"}</p>
      <div className="spread small">
        <span>任务进度</span>
        <strong>{project.progress}%</strong>
      </div>
      <progress value={project.progress} max={100} />
      <div className="spread small muted">
        <span>
          {project.completed_count} / {project.task_count} 项任务
        </span>
        <span>{project.due_date || "未设截止日期"}</span>
      </div>
    </Link>
  );
}
export function Pagination({
  offset,
  total,
  onChange,
}: {
  offset: number;
  total: number;
  onChange: (n: number) => void;
}) {
  return (
    <div className="pagination">
      <span>
        共 {total} 条 · 第 {Math.floor(offset / 20) + 1} 页
      </span>
      <Button
        variant="outline"
        disabled={offset === 0}
        onClick={() => onChange(Math.max(0, offset - 20))}
      >
        上一页
      </Button>
      <Button
        variant="outline"
        disabled={offset + 20 >= total}
        onClick={() => onChange(offset + 20)}
      >
        下一页
      </Button>
    </div>
  );
}
