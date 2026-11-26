"use client";
import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";
import { PageHeading } from "@/components/shared/work-ui";
import styles from "./growth.module.css";

export const root = "/api/growth";
export type Option = { id: string; title: string };
export type Options = {
  projects: Option[];
  tasks: Option[];
  achievements: Option[];
};
export type Observation = {
  kind: "strength" | "improvement";
  skill: string;
  category: string;
  conclusion: string;
  quote: string;
  suggestion: string;
};
export type Finding = {
  id: string;
  proposal: Observation;
  review: (Observation & { confirmed_gap: boolean }) | null;
  state: string;
  skill_id: string | null;
};
export type Feedback = {
  id: string;
  title: string;
  raw: string;
  kind: string;
  project_id: string | null;
  task_id: string | null;
  analyzed: boolean;
  findings: Finding[];
};
export type Skill = {
  id: string;
  name: string;
  category: string | null;
  description: string | null;
  status: string;
  achievements: {
    id: string;
    title: string;
    status: string;
    result: string | null;
    project_id: string | null;
    tasks: Option[];
    artifacts: { id: string; name: string }[];
  }[];
  feedback: (Observation & {
    id: string;
    finding_id: string;
    title: string;
    project_id: string | null;
    task_id: string | null;
    reviewed_at: string;
  })[];
  history?: { action: string; at: string }[];
};
export type Row = {
  requirement: string;
  skill: string;
  matched_skill: string | null;
  profile: Skill | null;
  status: string;
  action: string;
  task_id: string | null;
  reviewed_by?: string;
};
export type Report = {
  id: string;
  created_at: string;
  role: string;
  source: string;
  mode: string;
  results: Row[];
  inventory: { id: string; name: string; status: string }[] | null;
};
export const statusName: Record<string, string> = {
  supported: "有证据支持",
  insufficient: "证据不足",
  uncovered: "档案未覆盖",
  confirmed_gap: "本人确认有缺口",
  improving: "有待改进记录",
  mixed: "证据需综合判断",
};
export const path = (page: string, id: string) =>
  "/growth/" + page + "?id=" + id;
export function Header({ page }: { page: "feedback" | "skills" | "reports" }) {
  const pages = {
    feedback: [
      "工作反馈",
      "从原文中核对优势与改进点，决定哪些记录进入能力画像。",
    ],
    skills: [
      "我的能力画像",
      "从已确认的反馈与实际交付物，回看每项能力的依据。",
    ],
    reports: [
      "岗位能力对比",
      "对照岗位原文，找出证据充分、待补充和需要练习的能力。",
    ],
  };
  return (
    <>
      <PageHeading
        eyebrow="GROWTH INTELLIGENCE"
        title={pages[page][0]}
        description={pages[page][1]}
      />
      <nav className={styles.tabs} aria-label="成长智能">
        {Object.entries(pages).map(([key, [name]]) => (
          <Link
            key={key}
            href={"/growth/" + key}
            aria-current={page === key ? "page" : undefined}
          >
            {name}
          </Link>
        ))}
      </nav>
    </>
  );
}
export function useWrite() {
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  async function write<T>(
    url: string,
    body: unknown,
    onSuccess: (value: T) => void,
    method = "POST",
  ) {
    setBusy(true);
    setError("");
    try {
      const result = await api<T>(root + url, {
        method,
        body: body === undefined ? undefined : JSON.stringify(body),
        signal: AbortSignal.timeout(85000),
      });
      onSuccess(result);
    } catch (e) {
      setError(e instanceof Error ? e.message : "操作失败，可重试");
    } finally {
      setBusy(false);
    }
  }
  return { busy, error, write };
}
export function ErrorText({ message }: { message: string }) {
  return message ? (
    <p role="alert" className={styles.error}>
      {message}
    </p>
  ) : null;
}
export function Select({
  label,
  value,
  options,
  onChange,
  empty = "未关联",
}: {
  label: string;
  value: string;
  options: Option[];
  onChange: (v: string) => void;
  empty?: string;
}) {
  return (
    <label>
      {label}
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">{empty}</option>
        {options.map((o) => (
          <option key={o.id} value={o.id}>
            {o.title}
          </option>
        ))}
      </select>
    </label>
  );
}
export function SourceLinks({
  project,
  task,
  options,
}: {
  project: string | null;
  task: string | null;
  options?: Options;
}) {
  return (
    <div className={styles.links}>
      {project && (
        <Link href={"/projects/" + project}>
          {options?.projects.find((p) => p.id === project)?.title ??
            "查看关联项目"}
        </Link>
      )}
      {task && (
        <Link href={"/tasks/" + task}>
          {options?.tasks.find((t) => t.id === task)?.title ?? "查看关联任务"}
        </Link>
      )}
    </div>
  );
}
export function Evidence({ skill }: { skill: Skill }) {
  return (
    <div className={styles.evidence}>
      {skill.achievements.map((a) => (
        <div key={a.id}>
          <Link href={"/achievements/" + a.id}>{a.title}</Link>{" "}
          <small>
            {a.status === "confirmed"
              ? "已确认成果"
              : a.status === "archived"
                ? "已归档成果"
                : "草稿成果"}
          </small>
          {a.result && <p>{a.result}</p>}
          <SourceLinks project={a.project_id} task={null} />
          <div className={styles.links}>
            {a.tasks.map((t) => (
              <Link key={t.id} href={"/tasks/" + t.id}>
                {t.title}
              </Link>
            ))}
            {a.artifacts.map((f) => (
              <a
                key={f.id}
                href={
                  "/backend/api/achievements/" + a.id + "/attachments/" + f.id
                }
              >
                {f.name}
              </a>
            ))}
          </div>
        </div>
      ))}
      {skill.feedback.map((f) => (
        <div key={f.finding_id}>
          <Link href={path("feedback", f.id)}>{f.title}</Link>{" "}
          <small>
            {f.kind === "strength" ? "优势记录" : "改进记录"} ·{" "}
            {new Date(f.reviewed_at).toLocaleDateString()}
          </small>
          <p>{f.conclusion}</p>
          <blockquote>{f.quote}</blockquote>
          <SourceLinks project={f.project_id} task={f.task_id} />
        </div>
      ))}
      {!skill.achievements.length && !skill.feedback.length && (
        <p>证据不足，可关联成果或审核工作反馈。</p>
      )}
    </div>
  );
}
