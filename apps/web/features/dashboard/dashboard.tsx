"use client";
import Link from "next/link";
import { useState } from "react";
import {
  Plus,
  ArrowUpRight,
  CalendarDays,
  Activity,
  Clock,
  CheckCircle2,
} from "lucide-react";
import { useAuth } from "@/components/shared/auth-provider";
import { useResource } from "@/lib/use-resource";
import { Dashboard as DashboardData } from "@/lib/types";
import { Button } from "@/components/ui/button";
import {
  PageHeading,
  ResourceState,
  TaskRows,
  ProjectCard,
  Empty,
} from "@/components/shared/work-ui";
import { Modal } from "@/components/shared/modal";
import { TaskForm } from "@/features/tasks/task-form";
export function Dashboard() {
  const { user } = useAuth();
  const { data, error, refresh } = useResource<DashboardData>("/api/dashboard");
  const [create, setCreate] = useState(false);
  const stats = [
    {
      key: "today",
      title: "今日待办",
      icon: CalendarDays,
      note: "今天截止的未完成任务",
    },
    {
      key: "in_progress",
      title: "进行中",
      icon: Activity,
      note: "保持节奏，持续推进",
    },
    {
      key: "overdue",
      title: "已逾期",
      icon: Clock,
      note: "值得优先关注的事项",
    },
    {
      key: "recently_completed",
      title: "已完成",
      icon: CheckCircle2,
      note: "每一步行动都有意义",
    },
  ];
  return (
    <>
      <PageHeading
        eyebrow="YOUR WORKSPACE"
        title={`你好，${user?.display_name || ""}。`}
        description="理清当下的重点，让今天的努力更有方向。"
        action={
          <Button onClick={() => setCreate(true)}>
            <Plus size={17} />
            新建任务
          </Button>
        }
      />
      {!data ? (
        <ResourceState error={error} retry={refresh} />
      ) : (
        <>
          <div className="dashboard-banner">
            <div>
              <span className="live-dot" /> {data.date} · 你的工作概览
            </div>
            <span>循序推进，积累成长。</span>
          </div>
          <div className="stats-grid">
            {stats.map(({ key, title, icon: Icon, note }) => (
              <a
                href={"#" + key}
                className={
                  "stat-card " +
                  (key === "overdue" && data.counts[key] > 0 ? "attention" : "")
                }
                key={key}
              >
                <div className="spread">
                  <span>{title}</span>
                  <Icon size={19} />
                </div>
                <strong>{data.counts[key]}</strong>
                <small>{note}</small>
              </a>
            ))}
          </div>
          <div className="dashboard-grid">
            <section className="panel" id="today">
              <div className="section-heading">
                <h2>
                  今日待办 <span>{data.counts.today}</span>
                </h2>
                <Link href="/tasks">
                  全部任务 <ArrowUpRight size={14} />
                </Link>
              </div>
              <TaskRows items={data.today} />
            </section>
            <section className="panel" id="upcoming">
              <div className="section-heading">
                <h2>
                  即将到期 <span>{data.counts.upcoming}</span>
                </h2>
                <small className="muted">未来 7 天</small>
              </div>
              <TaskRows items={data.upcoming} />
            </section>
          </div>
          <section className="project-section">
            <div className="section-heading">
              <h2>
                活跃项目 <span>{data.counts.active_projects}</span>
              </h2>
              <Link href="/projects">
                查看全部 <ArrowUpRight size={14} />
              </Link>
            </div>
            {data.active_projects.length ? (
              <div className="project-grid">
                {data.active_projects.map((project) => (
                  <ProjectCard key={project.id} project={project} />
                ))}
              </div>
            ) : (
              <div className="panel">
                <Empty
                  text="还没有进行中的项目"
                  hint="在项目管理中新建项目，并设置为进行中。"
                />
              </div>
            )}
          </section>
          <div className="dashboard-grid">
            {[
              {
                key: "in_progress",
                title: "进行中的任务",
                items: data.in_progress,
              },
              { key: "overdue", title: "已逾期任务", items: data.overdue },
              {
                key: "recently_completed",
                title: "最近完成",
                items: data.recently_completed,
              },
            ].map((group) => (
              <section className="panel" id={group.key} key={group.key}>
                <div className="section-heading">
                  <h2>
                    {group.title} <span>{data.counts[group.key]}</span>
                  </h2>
                </div>
                <TaskRows items={group.items} />
              </section>
            ))}
            <section className="panel">
              <div className="section-heading">
                <h2>
                  最近成果 <span>{data.counts.achievements}</span>
                </h2>
                <Link href="/achievements">
                  查看档案 <ArrowUpRight size={14} />
                </Link>
              </div>
              {data.achievements.length ? (
                data.achievements.map((item) => (
                  <Link
                    className="achievement-row"
                    href={"/achievements/" + item.id}
                    key={item.id}
                  >
                    <strong>{item.title}</strong>
                    <p>{item.result || "暂无结果描述"}</p>
                  </Link>
                ))
              ) : (
                <Empty
                  text="还没有已确认的成果"
                  hint="真实成果将在这里沉淀，不会自动编造成绩。"
                />
              )}
            </section>
          </div>
        </>
      )}
      {create && (
        <Modal title="新建任务" onClose={() => setCreate(false)}>
          <TaskForm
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
