import { Achievement, Project, Task } from "@/lib/types";
export type Evidence = {
  id: string;
  name: string;
  size_bytes: number;
  media_type: string;
  sha256: string;
  created_at: string;
};
export type AchievementRecord = Achievement & {
  description: string | null;
  project_id: string | null;
  task_ids: string[];
  completed_at: string | null;
  achievement_type: string;
  tags: string[];
  situation: string | null;
  responsibility: string | null;
  action: string | null;
  impact_summary: string | null;
  updated_at: string;
  tasks: Task[];
  project: Project | null;
  attachments: Evidence[];
};
export const states: Record<string, string> = {
  draft: "草稿",
  confirmed: "已确认",
  archived: "已归档",
};
