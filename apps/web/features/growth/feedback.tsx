"use client";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { ResourceState } from "@/components/shared/work-ui";
import { useResource } from "@/lib/use-resource";
import {
  ErrorText,
  Header,
  Select,
  SourceLinks,
  path,
  root,
  useWrite,
} from "./shared";
import type { Feedback, Finding, Options } from "./shared";
import s from "./growth.module.css";

function FindingCard({
  item,
  refresh,
}: {
  item: Finding;
  refresh: () => void;
}) {
  const [draft, setDraft] = useState(item.review ?? item.proposal);
  const [gap, setGap] = useState(false);
  const { write, busy, error } = useWrite();
  const review = (state: string) =>
    write(
      "/findings/" + item.id + "/review",
      { state, edit: draft, confirmed_gap: state === "accepted" && gap },
      refresh,
    );
  return (
    <article className={s.item} data-testid={"finding-" + item.id}>
      <div className={s.meta}>
        <span className={s.tag}>
          {draft.kind === "strength" ? "表现优势" : "改进事项"}
        </span>
        {item.state === "pending"
          ? "待审核"
          : item.state === "accepted"
            ? "已加入画像"
            : "已拒绝"}
      </div>
      <h3>
        {draft.skill} · {draft.conclusion}
      </h3>
      <blockquote>{draft.quote}</blockquote>
      <p>{draft.suggestion}</p>
      {item.state === "pending" ? (
        <>
          <details>
            <summary>修改结论与能力归属</summary>
            <div className={s.stack}>
              <label>
                结论类型
                <select
                  value={draft.kind}
                  onChange={(e) => {
                    setDraft({
                      ...draft,
                      kind: e.target.value as "strength" | "improvement",
                    });
                    setGap(false);
                  }}
                >
                  <option value="strength">表现优势</option>
                  <option value="improvement">改进事项</option>
                </select>
              </label>
              {(
                [
                  ["skill", "能力名称"],
                  ["category", "类别"],
                  ["conclusion", "结论"],
                  ["quote", "原文引文"],
                  ["suggestion", "改进建议"],
                ] as const
              ).map(([field, label]) => (
                <label key={field}>
                  {label}
                  <input
                    value={draft[field]}
                    onChange={(e) =>
                      setDraft({ ...draft, [field]: e.target.value })
                    }
                  />
                </label>
              ))}
            </div>
          </details>
          {draft.kind === "improvement" && (
            <label>
              <span>
                <input
                  type="checkbox"
                  checked={gap}
                  onChange={(e) => setGap(e.target.checked)}
                />{" "}
                我确认这条反馈反映当前能力缺口
              </span>
            </label>
          )}
          <div className={s.actions}>
            <Button disabled={busy} onClick={() => review("accepted")}>
              确认加入画像
            </Button>
            <Button
              variant="outline"
              disabled={busy}
              onClick={() => review("rejected")}
            >
              拒绝
            </Button>
          </div>
        </>
      ) : (
        item.skill_id && (
          <Link href={path("skills", item.skill_id)}>查看对应能力</Link>
        )
      )}
      <ErrorText message={error} />
    </article>
  );
}

function Detail({ id, options }: { id: string; options: Options }) {
  const data = useResource<Feedback>(root + "/feedback/" + id);
  const { write, busy, error } = useWrite();
  if (!data.data)
    return <ResourceState error={data.error} retry={data.refresh} />;
  const f = data.data;
  return (
    <div className={s.stack}>
      <section className={s.section}>
        <div className={s.meta}>{f.kind}</div>
        <h2>{f.title}</h2>
        <blockquote>{f.raw}</blockquote>
        <SourceLinks
          project={f.project_id}
          task={f.task_id}
          options={options}
        />
      </section>
      <section className={s.section}>
        <h2>反馈分析</h2>
        {!f.analyzed ? (
          <>
            <p>分析时将这份反馈原文发送至已配置的模型服务。</p>
            <Button
              disabled={busy}
              onClick={() =>
                write("/feedback/" + id + "/analyze", {}, data.refresh)
              }
            >
              {busy ? "分析中…" : "分析反馈"}
            </Button>
          </>
        ) : f.findings.length ? (
          f.findings.map((item) => (
            <FindingCard key={item.id} item={item} refresh={data.refresh} />
          ))
        ) : (
          <p>原文中没有可核实的能力结论。</p>
        )}
        <ErrorText message={error} />
      </section>
    </div>
  );
}

function NewFeedback({
  options,
  saved,
}: {
  options: Options;
  saved: (id: string) => void;
}) {
  const [project, setProject] = useState(""),
    [task, setTask] = useState("");
  const { write, busy, error } = useWrite();
  return (
    <form
      className={s.section + " " + s.stack}
      onSubmit={(e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        void write<Feedback>(
          "/feedback",
          {
            title: f.get("title"),
            raw: f.get("raw"),
            kind: f.get("kind"),
            project_id: project || null,
            task_id: task || null,
          },
          (r) => saved(r.id),
        );
      }}
    >
      <h2>记录一份反馈</h2>
      <div className={s.two}>
        <label>
          反馈标题
          <input
            name="title"
            required
            maxLength={100}
            placeholder="例如：访谈项目复盘"
          />
        </label>
        <label>
          反馈类型
          <select name="kind">
            {["导师评价", "项目复盘", "工作总结", "其他"].map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
        </label>
      </div>
      <label>
        反馈原文
        <textarea
          name="raw"
          required
          maxLength={16000}
          rows={7}
          placeholder="粘贴真实评价，保留原话与上下文。"
        />
      </label>
      <div className={s.two}>
        <Select
          label="关联项目"
          value={project}
          options={options.projects}
          onChange={setProject}
        />
        <Select
          label="关联任务"
          value={task}
          options={options.tasks}
          onChange={setTask}
        />
      </div>
      <ErrorText message={error} />
      <div>
        <Button type="submit" disabled={busy}>
          保存原文
        </Button>
      </div>
    </form>
  );
}

export function FeedbackPage() {
  const options = useResource<Options>(root + "/options"),
    list = useResource<Feedback[]>(root + "/feedback");
  const id = useSearchParams().get("id"),
    router = useRouter();
  return (
    <>
      <Header page="feedback" />
      {options.data && list.data ? (
        <div className={s.grid}>
          <aside className={s.rail}>
            <h2>反馈记录</h2>
            <Link href="/growth/feedback">＋ 记录反馈</Link>
            {list.data.map((f) => (
              <Link
                key={f.id}
                aria-current={id === f.id}
                href={path("feedback", f.id)}
              >
                {f.title}
                <small>{f.kind}</small>
              </Link>
            ))}
            {!list.data.length && <p>还没有工作反馈。</p>}
          </aside>
          {id ? (
            <Detail key={id} id={id} options={options.data} />
          ) : (
            <NewFeedback
              options={options.data}
              saved={(fid) => {
                list.refresh();
                router.push(path("feedback", fid));
              }}
            />
          )}
        </div>
      ) : (
        <ResourceState
          error={options.error || list.error}
          retry={() => {
            list.refresh();
            options.refresh();
          }}
        />
      )}
    </>
  );
}
