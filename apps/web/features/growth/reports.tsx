"use client";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { ResourceState } from "@/components/shared/work-ui";
import { useResource } from "@/lib/use-resource";
import {
  Evidence,
  ErrorText,
  Header,
  Select,
  path,
  root,
  statusName,
  useWrite,
} from "./shared";
import type { Report, Row, Skill } from "./shared";
import s from "./growth.module.css";

const explanations: Record<string, string> = {
  supported:
    "有已确认的成果或已采纳的优势反馈，请结合原文判断与岗位的匹配程度。",
  uncovered: "当前档案未覆盖这项岗位要求，个人是否具备仍待核实。",
  insufficient: "已登记相关能力，尚缺可核实的正向证据。",
  improving: "有已采纳的改进反馈；可通过一次具体交付补充证据。",
  confirmed_gap: "本人已根据原文确认这项能力需要补足。",
  mixed: "同时存在正向证据和本人确认的缺口，建议核对具体情境。",
};
function Requirement({
  row,
  skills,
  url,
  refresh,
}: {
  row: Row;
  skills: Skill[];
  url: string;
  refresh: () => void;
}) {
  const [chosen, setChosen] = useState(row.profile?.id ?? ""),
    [action, setAction] = useState(row.action);
  const [title, setTitle] = useState(row.action.slice(0, 200));
  const savedEvidence = [
    ...(row.profile?.feedback.map((f) => f.finding_id) ?? []),
    ...(row.profile?.achievements.map((a) => a.id) ?? []),
  ];
  const [selected, setSelected] = useState<string[]>(savedEvidence);
  const reviewSaved =
    row.reviewed_by &&
    chosen === (row.profile?.id ?? "") &&
    action === row.action &&
    selected.length === savedEvidence.length &&
    selected.every((id) => savedEvidence.includes(id));
  const profile = skills.find((p) => p.id === chosen);
  const choices = [
    ...(profile?.feedback.map((f) => ({
      id: f.finding_id,
      text: f.conclusion,
    })) ?? []),
    ...(profile?.achievements.map((a) => ({ id: a.id, text: a.title })) ?? []),
  ];
  const { write, busy, error } = useWrite();
  return (
    <article className={s.section} data-testid={"requirement-" + row.status}>
      <div className={s.meta}>
        岗位要求 <span className={s.tag}>{statusName[row.status]}</span>
      </div>
      <h2>{row.skill}</h2>
      <blockquote>{row.requirement}</blockquote>
      <p>{explanations[row.status]}</p>
      {row.profile && (
        <>
          <Link href={path("skills", row.profile.id)}>
            能力档案 · {row.profile.name}
          </Link>
          <details>
            <summary>查看分析时的证据</summary>
            <Evidence skill={row.profile} />
          </details>
        </>
      )}
      <h3>建议的下一步</h3>
      <p>{row.action}</p>
      {row.task_id ? (
        <Link href={"/tasks/" + row.task_id}>查看已创建的成长任务</Link>
      ) : (
        <>
          <details>
            <summary>审核能力匹配与建议</summary>
            <div className={s.stack}>
              <Select
                label="对应能力"
                options={skills.map((x) => ({ id: x.id, title: x.name }))}
                value={chosen}
                empty="档案未覆盖"
                onChange={(id) => {
                  setChosen(id);
                  setSelected([]);
                }}
              />
              {choices.length > 0 && (
                <fieldset>
                  <legend>支持这条要求的证据</legend>
                  {choices.map((e) => (
                    <label key={e.id}>
                      <span>
                        <input
                          type="checkbox"
                          checked={selected.includes(e.id)}
                          onChange={(ev) =>
                            setSelected(
                              ev.target.checked
                                ? [...selected, e.id]
                                : selected.filter((id) => id !== e.id),
                            )
                          }
                        />{" "}
                        {e.text}
                      </span>
                    </label>
                  ))}
                </fieldset>
              )}
              <label>
                改进建议
                <textarea
                  value={action}
                  maxLength={500}
                  onChange={(e) => setAction(e.target.value)}
                />
              </label>
              <Button
                variant="outline"
                disabled={busy || !action.trim()}
                onClick={() =>
                  write(
                    url + "/review",
                    {
                      skill_id: chosen || null,
                      action,
                      evidence_ids: selected,
                    },
                    refresh,
                  )
                }
              >
                保存审核结果
              </Button>
            </div>
          </details>
          {reviewSaved ? (
            <details>
              <summary>转为正式任务</summary>
              <div className={s.stack}>
                <label>
                  成长任务标题
                  <input
                    maxLength={200}
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                  />
                </label>
                <div>
                  <Button
                    disabled={busy || !title.trim()}
                    onClick={() => write(url + "/task", { title }, refresh)}
                  >
                    确认创建任务
                  </Button>
                </div>
              </div>
            </details>
          ) : (
            <p>请先完成能力匹配与建议审核，保存后即可创建成长任务。</p>
          )}
        </>
      )}
      <ErrorText message={error} />
    </article>
  );
}

function Detail({ id, skills }: { id: string; skills: Skill[] }) {
  const data = useResource<Report>(root + "/reports/" + id);
  if (!data.data)
    return <ResourceState error={data.error} retry={data.refresh} />;
  const report = data.data;
  return (
    <div className={s.stack}>
      <section className={s.section}>
        <div className={s.meta}>
          历史报告 · {report.mode === "jd" ? "招聘 JD" : "手动岗位要求"}
        </div>
        <h2>{report.role}</h2>
        <p>
          {report.results.length} 条要求 ·{" "}
          {report.results.filter((r) => r.status === "supported").length}{" "}
          条有证据支持
        </p>
        <details>
          <summary>查看岗位原文</summary>
          <blockquote>{report.source}</blockquote>
        </details>
        {report.inventory && (
          <details>
            <summary>分析时的能力档案（{report.inventory.length}）</summary>
            {report.inventory.length ? (
              report.inventory.map((skill) => (
                <p key={skill.id}>
                  {skill.name} · {statusName[skill.status]}
                </p>
              ))
            ) : (
              <p>分析时还没有登记能力。</p>
            )}
          </details>
        )}
        {!report.results.length && (
          <p>原文没有可核实的岗位能力要求。可以手动输入要求后另建报告。</p>
        )}
      </section>
      {report.results.map((row, i) => (
        <Requirement
          key={i + row.action + (row.profile?.id ?? "")}
          row={row}
          skills={skills}
          url={"/reports/" + id + "/requirements/" + i}
          refresh={data.refresh}
        />
      ))}
    </div>
  );
}

export function ReportsPage() {
  const list = useResource<Report[]>(root + "/reports"),
    skills = useResource<Skill[]>(root + "/skills");
  const id = useSearchParams().get("id"),
    router = useRouter();
  const { write, busy, error } = useWrite(),
    [mode, setMode] = useState("jd");
  return (
    <>
      <Header page="reports" />
      {list.data && skills.data ? (
        <div className={s.grid}>
          <aside className={s.rail}>
            <h2>历史分析</h2>
            <Link href="/growth/reports">＋ 对比新岗位</Link>
            {list.data.map((r) => (
              <Link
                key={r.id}
                href={path("reports", r.id)}
                aria-current={r.id === id}
              >
                {r.role}
                <small>{new Date(r.created_at).toLocaleString()}</small>
              </Link>
            ))}
            {!list.data.length && <p>还没有岗位分析。</p>}
          </aside>
          {id ? (
            <Detail id={id} key={id} skills={skills.data} />
          ) : (
            <form
              className={s.section + " " + s.stack}
              onSubmit={(e) => {
                e.preventDefault();
                const f = new FormData(e.currentTarget);
                void write<Report>(
                  "/reports",
                  { role: f.get("role"), source: f.get("source"), mode },
                  (r) => {
                    list.refresh();
                    router.push(path("reports", r.id));
                  },
                );
              }}
            >
              <h2>选择目标岗位</h2>
              <div className={s.two}>
                <label>
                  岗位名称
                  <input
                    name="role"
                    required
                    maxLength={100}
                    placeholder="例如：用户研究员"
                  />
                </label>
                <label>
                  要求来源
                  <select
                    value={mode}
                    onChange={(e) => setMode(e.target.value)}
                  >
                    <option value="jd">招聘 JD</option>
                    <option value="manual">手动维护</option>
                  </select>
                </label>
              </div>
              <label>
                {mode === "jd" ? "招聘 JD 原文" : "岗位要求（每行一条）"}
                <textarea required name="source" rows={8} maxLength={16000} />
              </label>
              <p>
                分析会发送岗位原文、能力名称与类别，以及每项能力最近最多四条已采纳反馈摘要和四项已确认成果摘要。附件内容保留在工作空间内。
              </p>
              <ErrorText message={error} />
              <div>
                <Button type="submit" disabled={busy}>
                  {busy ? "正在分析…" : "分析岗位要求"}
                </Button>
              </div>
            </form>
          )}
        </div>
      ) : (
        <ResourceState
          error={list.error || skills.error}
          retry={() => {
            list.refresh();
            skills.refresh();
          }}
        />
      )}
    </>
  );
}
