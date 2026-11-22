export type User = {
  id: string;
  email: string;
  display_name: string;
  timezone: string;
  workspace: { id: string; name: string };
};
export type Project = {
  id: string;
  name: string;
  description: string | null;
  status: string;
  priority: string;
  start_date: string | null;
  due_date: string | null;
  progress: number;
  task_count: number;
  completed_count: number;
};
export type Task = {
  id: string;
  title: string;
  description: string | null;
  status: string;
  priority: string;
  project_id: string | null;
  start_at: string | null;
  due_at: string | null;
  completed_at: string | null;
};
export type Achievement = {
  id: string;
  title: string;
  status: string;
  result: string | null;
  confirmed_at: string | null;
  created_at: string;
};
export type PageData<T> = { items: T[]; total: number };
export type Dashboard = {
  date: string;
  timezone: string;
  counts: Record<string, number>;
  today: Task[];
  in_progress: Task[];
  overdue: Task[];
  upcoming: Task[];
  recently_completed: Task[];
  active_projects: Project[];
  achievements: Achievement[];
};
export const taskStates: Record<string, string> = {
  todo: "待处理",
  in_progress: "进行中",
  waiting: "等待中",
  blocked: "需要行动",
  done: "已完成",
  cancelled: "已取消",
};
export const projectStates: Record<string, string> = {
  planning: "规划中",
  active: "进行中",
  paused: "已暂停",
  completed: "已完成",
  archived: "已归档",
};
export const priorities: Record<string, string> = {
  low: "低",
  medium: "中",
  high: "高",
  urgent: "紧急",
};
export function formatTime(value: string | null, zone = "Asia/Shanghai") {
  return value
    ? new Intl.DateTimeFormat("zh-CN", {
        timeZone: zone,
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      }).format(new Date(value))
    : "未设置";
}
// Profiles currently use Asia/Shanghai. Interpret inputs independently of OS timezone.
export function toInputTime(value: string | null) {
  return value
    ? new Date(new Date(value).getTime() + 8 * 3600000)
        .toISOString()
        .slice(0, 16)
    : "";
}
export function fromInputTime(value: string) {
  return value ? new Date(`${value}:00+08:00`).toISOString() : null;
}
