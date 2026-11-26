"use client";
import { useEffect, useRef, useState } from "react";
import { useParams, useSearchParams, useRouter } from "next/navigation";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { PageHeading, ResourceState } from "@/components/shared/work-ui";
import { api } from "@/lib/api";
import { useResource } from "@/lib/use-resource";
import { LegacyInboxDetail } from "./inbox-detail";
import styles from "./v2-review.module.css";

type State = "pending" | "accepted" | "rejected";
type Evidence = { quote: string; spans: [number, number][]; version?: number; selected_span?: [number, number] };
const kinds = {
  task: "候选任务",
  background: "背景",
  date: "时间",
  constraint: "约束",
  ambiguity: "待澄清",
};
const states = { pending: "待审核", accepted: "已接受", rejected: "已拒绝" };
const roleNames: Record<string, string> = {
  deadline: "截止",
  start: "开始",
  event: "事件",
  unknown: "待确定",
};
const relationNames: Record<string, string> = {
  applies_to: "适用于",
  context_of: "背景日期",
  qualified_by: "受此日期限定",
  questions: "需要澄清",
};
type Item = {
  id: string;
  kind: keyof typeof kinds;
  state: State;
  evidence: Evidence[];
  reviewed_text: string | null;
  task_id: string | null;
  precision_only?: boolean;
  proposal: {
    text: string;
    time?: {
      raw: string;
      role: string;
      tense: string;
      bound: string;
      form: string;
    };
  };
  clarification: {
    state: string;
    kind?: string;
    severity?: string;
    reason?: string;
    answers?: Record<string, { reason: string }>;
    fact_ids?: string[];
    link_ids?: string[];
  } | null;
};
type Edge = {
  id: string;
  from_id: string;
  to_id: string;
  relation: string;
  state: State;
  evidence: Evidence[];
};
type Graph = {
  raw_text: string;
  id: string;
  items: Item[];
  links: Edge[];
  history: {
    id: string;
    action: string;
    created_at: string;
    actor_id: string;
  }[];
};
type Attempt = {
  id: string;
  attempt: number;
  status: string;
  expired?: boolean;
  error: string | null;
  model: string;
};
type Source = {
  id: string;
  source_protocol: number;
  raw_text: string;
  batches: { id: string; generation: number }[];
  attempts: Attempt[];
};
type Write = (suffix: string, body: object, method?: string) => Promise<void>;
const title = (i: Item) => i.reviewed_text ?? i.proposal.text;
const messages: Record<string, string> = {
  review_required: "请先审核适用于该任务的事实和关联。",
  clarification_required: "仍有待澄清的问题，请核对原文及关联。",
  question_cycle: "疑问关联形成循环，请核对关联并在新提取版本中纠正。",
  missing_evidence_audit: "缺少匹配的引文选择记录，请核对证据。",
  missing_answer_audit: "缺少对应的答复审核记录，请核对证据。",
  outside_delivery_window: "所选时间超出已确认的强制交付范围，请调整截止时间。",
  confirmed_time_required:
    "请明确确认具体截止时间，或对仅缺时刻的日期主动暂缓。",
  date_link_review_required: "请先审核该日期与本任务的归属关联。",
  unassigned_date: "仍有日期未确认归属。",
  stale_evidence_version: "引文位置已更新，请刷新后重新选择。",
  ambiguous_evidence: "引文存在多个位置，需先澄清出处。",
  confirm_distinct_task: "历史版本已有人工决定，请先确认这是独立新增事项。",
  historical_read_only: "该版本已归入历史，请打开最新版本。",
};
function EvidenceList({ parts, source, owner, write, disabled, state }: {
  parts: Evidence[]; source: string[]; owner: string; write: Write; disabled: boolean; state: State;
}) {
  return (
    <div className={styles.evidence}>
      {parts.map((p, i) => (
        <blockquote key={i}>
          {p.quote}
          {p.spans.length === 1 ? <small>原文位置 {p.spans[0].join("–")}</small> : (
            <details open>
              <summary>{p.selected_span ? "已选原文位置 " + p.selected_span.join("–") : "引文重复，请核对原文位置"}</summary>
              {p.spans.map(([start, end], n) => (
                <div key={start} className={styles.occurrence}>
                  <small>第 {n + 1} 处 · {start}–{end}</small>
                  <span>{source.slice(Math.max(0, start - 18), start).join("")}<mark>{p.quote}</mark>{source.slice(end, end + 18).join("")}</span>
                  {p.selected_span?.[0] === start ? <strong>已选</strong> : !disabled && (!p.selected_span || state === "pending") && (
                    <Button variant="outline" onClick={() => write(owner + "/evidence", { index: i, start, end, expected_version: p.version ?? 0, operation_id: crypto.randomUUID() })}>
                      选择第 {n + 1} 处
                    </Button>
                  )}
                </div>
              ))}
            </details>
          )}
        </blockquote>
      ))}
    </div>
  );
}
function LinkRow({
  edge,
  source,
  items,
  write,
  disabled,
}: {
  edge: Edge;
  source: string[];
  items: Map<string, Item>;
  write: Write;
  disabled: boolean;
}) {
  const [reply, setReply] = useState("");
  const question = items.get(edge.from_id)!;
  const answer = question.clarification?.answers?.[edge.id];
  return (
    <div className={styles.edge} data-testid="review-link">
      <div>
        <strong>{title(items.get(edge.from_id)!)}</strong> ·{" "}
        {relationNames[edge.relation]} · {title(items.get(edge.to_id)!)}
      </div>
      <details>
        <summary>关联证据 · {states[edge.state]}</summary>
        <EvidenceList parts={edge.evidence} state={edge.state} source={source} owner={"/links/" + edge.id} write={write} disabled={disabled || edge.state === "rejected"} />
      </details>
      {edge.relation === "questions" && edge.state === "accepted" &&
        question.state === "accepted" && (
          answer ? <p>人工澄清 · {answer.reason}</p> : !disabled && (
            <div>
              <label>
                此关联的澄清答复
                <input value={reply} maxLength={500} onChange={(e) => setReply(e.target.value)} />
              </label>
              <Button variant="outline" disabled={!reply.trim()}
                onClick={() => write("/links/" + edge.id + "/answer", { reason: reply.trim() })}>
                保存澄清答复
              </Button>
            </div>
          )
        )}
      {edge.state === "pending" && (
        <div className="actions">
          {(["accepted", "rejected"] as const).map((s) => (
            <Button
              variant="outline"
              key={s}
              disabled={disabled || (s === "accepted" && edge.relation === "applies_to" && question.clarification?.state === "none_applicable")}
              onClick={() =>
                write("/links/review", { link_id: edge.id, state: s })
              }
            >
              {s === "accepted" ? "接受关联" : "拒绝关联"}
            </Button>
          ))}
        </div>
      )}
    </div>
  );
}
function Candidate({
  item,
  edges,
  items,
  write,
  disabled,
  repeat,
  hasAcceptedTarget,
  source,
}: {
  item: Item;
  edges: Edge[];
  items: Map<string, Item>;
  write: Write;
  disabled: boolean;
  repeat: boolean;
  hasAcceptedTarget: boolean;
  source: string[];
}) {
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(title(item));
  const [when, setWhen] = useState("");
  const [reference, setReference] = useState("");
  const [reason, setReason] = useState("");
  const [distinct, setDistinct] = useState(false);
  const [excluded, setExcluded] = useState("");
  const [target, setTarget] = useState("");
  const [clockId, setClockId] = useState("");
  const clockEdges = edges.filter(
    (e) =>
      e.relation === "applies_to" &&
      e.state === "accepted" &&
      items.get(e.from_id)?.state === "accepted" &&
      items.get(e.from_id)?.proposal.time?.role === "deadline" &&
      !["no_deadline", "lower"].includes(items.get(e.from_id)?.proposal.time?.bound ?? ""),
  );
  const clock =
    clockEdges.length === 1
      ? clockEdges[0]
      : clockEdges.find((e) => e.id === clockId);
  const date = clock && items.get(clock.from_id);
  const issue = item.clarification;
  const decide = (state: State) => {
    const time =
      state === "accepted" && clock && when
        ? {
            decision: "confirm_time",
            candidate_task_id: item.id,
            date_id: clock.from_id,
            link_id: clock.id,
            confirmed_time: new Date(when).toISOString(),
            timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
            reference_time: reference
              ? new Date(reference).toISOString()
              : null,
          }
        : undefined;
    return write("/items/review", {
      decision: { item_id: item.id, state },
      time_decision: time,
      distinct_task: state === "accepted" && distinct,
    });
  };
  return (
    <article className={styles.card} data-testid={"item-" + item.kind}>
      <header>
        <span>{kinds[item.kind]}</span>
        <small>{states[item.state]}</small>
      </header>
      <h3>{title(item)}</h3>
      {item.proposal.time && (
        <p>
          {roleNames[item.proposal.time.role]} · {item.proposal.time.raw} ·{" "}
          {
            { current: "当前", historical: "历史", unknown: "时态待定" }[
              item.proposal.time.tense
            ]
          }
        </p>
      )}
      <EvidenceList parts={item.evidence} state={item.state} source={source} owner={"/items/" + item.id} write={write} disabled={disabled || item.state === "rejected" || (item.kind === "task" && item.state === "accepted")} />
      {edges.map((e) => (
        <LinkRow
          key={e.id}
          source={source}
          edge={e}
          items={items}
          write={write}
          disabled={disabled}
        />
      ))}
      {issue?.state === "open" && (
        <p role="alert" className={styles.notice}>
          {issue.kind === "unassigned"
            ? "日期归属待确认"
            : issue.kind === "ambiguity"
              ? (messages[issue.reason ?? ""] ?? "原文含待澄清信息")
              : issue.severity === "hard"
                ? "强制时间冲突"
                : "潜在时间冲突"}{" "}
          · 请核对
          {issue.fact_ids?.map((id) => items.get(id)?.proposal.text).join("、")}
          。
        </p>
      )}
      {issue?.state === "deferred" && (
        <p className={styles.notice}>日期已归属，时刻待补充 · {issue.reason}</p>
      )}
      {item.state === "pending" && !disabled && (
        <>
          {editing && (
            <label>
              审核文本
              <input
                value={text}
                maxLength={200}
                onChange={(e) => setText(e.target.value)}
              />
            </label>
          )}
          {issue?.state === "open" && issue.severity && (
            <details>
              <summary>澄清约束归属</summary>
              <label>
                不适用于此任务的要求
                <select
                  value={excluded}
                  onChange={(e) => setExcluded(e.target.value)}
                >
                  <option value="">选择要修正的关联</option>
                  {edges
                    .filter((e) => issue.link_ids?.includes(e.id))
                    .map((e) => (
                      <option key={e.id} value={e.id}>
                        {title(items.get(e.from_id)!)}
                      </option>
                    ))}
                </select>
              </label>
              <label>
                人工澄清理由
                <input
                  value={reason}
                  maxLength={500}
                  onChange={(e) => setReason(e.target.value)}
                />
              </label>
              <Button
                variant="outline"
                disabled={!excluded || !reason.trim()}
                onClick={() =>
                  write("/items/" + item.id + "/resolve-window", {
                    link_id: excluded,
                    reason,
                  })
                }
              >
                记录理由并排除此关联
              </Button>
            </details>
          )}
          {clockEdges.length > 1 && !editing && issue?.state !== "open" && (
            <label>
              确认时间所依据的日期
              <select
                value={clockId}
                onChange={(e) => setClockId(e.target.value)}
              >
                <option value="">请选择日期</option>
                {clockEdges.map((e) => (
                  <option key={e.id} value={e.id}>
                    {items.get(e.from_id)?.proposal.time?.raw}
                  </option>
                ))}
              </select>
            </label>
          )}
          {clock && !editing && issue?.state !== "open" && (
            <details>
              <summary>确认截止时间或暂缓具体时刻</summary>
              <label>
                截止时间（本地时区）
                <input
                  type="datetime-local"
                  value={when}
                  onChange={(e) => setWhen(e.target.value)}
                />
              </label>
              {date?.proposal.time?.form === "relative" && (
                <label>
                  原文参照时间（本地时区）
                  <input
                    type="datetime-local"
                    value={reference}
                    onChange={(e) => setReference(e.target.value)}
                  />
                </label>
              )}
              {date?.precision_only && (
                <>
                  <label>
                    暂缓原因
                    <input
                      value={reason}
                      onChange={(e) => setReason(e.target.value)}
                      maxLength={500}
                    />
                  </label>
                  <Button
                    variant="outline"
                    disabled={!reason.trim()}
                    onClick={() =>
                      write("/items/" + item.id + "/defer-date", {
                        reason,
                        link_id: clock.id,
                      })
                    }
                  >
                    暂缓具体时刻
                  </Button>
                </>
              )}
            </details>
          )}
          {item.kind === "task" && repeat && (
            <label>
              <input
                type="checkbox"
                checked={distinct}
                onChange={(e) => setDistinct(e.target.checked)}
              />{" "}
              确认是独立新增事项
            </label>
          )}
          <div className="actions">
            {editing ? (
              <>
                <Button
                  disabled={!text.trim()}
                  onClick={() => write("/items/" + item.id, { text }, "PATCH")}
                >
                  保存修改
                </Button>
                <Button variant="outline" onClick={() => setEditing(false)}>
                  取消
                </Button>
              </>
            ) : (
              <>
                <Button
                  disabled={
                    issue?.state === "open" ||
                    Boolean(
                      when &&
                        date?.proposal.time?.form === "relative" &&
                        !reference,
                    )
                  }
                  onClick={() => decide("accepted")}
                >
                  {item.kind === "task" ? "确认并创建任务" : "接受事实"}
                </Button>
                <Button variant="outline" onClick={() => decide("rejected")}>
                  拒绝{item.kind === "task" ? "任务" : "事实"}
                </Button>
                <Button variant="outline" onClick={() => setEditing(true)}>
                  修改文本
                </Button>
              </>
            )}
          </div>
        </>
      )}
      {item.task_id && (
        <Link className="text-link" href={"/tasks/" + item.task_id}>
          查看任务 →
        </Link>
      )}
      {issue?.state === "none_applicable" && <p>已确认不适用于本批次任何任务 · {issue.reason}</p>}
      {item.kind === "date" && issue?.state !== "none_applicable" &&
        item.proposal.time?.tense !== "historical" &&
        item.state !== "rejected" &&
        !disabled && (
          <details>
            <summary>指定适用任务</summary>
            <label>
              关联任务
              <select
                value={target}
                onChange={(e) => setTarget(e.target.value)}
              >
                <option value="">选择候选任务</option>
                {Array.from(items.values())
                  .filter((i) => i.kind === "task" && i.state === "pending")
                  .map((i) => (
                    <option key={i.id} value={i.id}>
                      {title(i)}
                    </option>
                  ))}
              </select>
            </label>
            <Button
              variant="outline"
              disabled={!target}
              onClick={() =>
                write("/items/" + item.id + "/assign", { task_id: target })
              }
            >
              添加待审核关联
            </Button>
            {!hasAcceptedTarget && (
              <div>
                <label>
                  均不适用的理由
                  <input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} />
                </label>
                <Button variant="outline" disabled={!reason.trim()}
                  onClick={() => write("/items/" + item.id + "/none-applicable", { reason: reason.trim() })}>
                  确认不适用于任何候选任务
                </Button>
              </div>
            )}
          </details>
        )}
    </article>
  );
}
function Batch({
  path,
  historical,
  repeat,
}: {
  path: string;
  historical: boolean;
  repeat: boolean;
}) {
  const graph = useResource<Graph>(path);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const write: Write = async (suffix, body, method = "POST") => {
    setBusy(true);
    setError("");
    try {
      await api(path + suffix, { method, body: JSON.stringify(body) });
      graph.refresh();
    } catch (e) {
      const msg = (e as Error).message;
      setError(messages[msg] ?? msg);
    } finally {
      setBusy(false);
    }
  };
  if (!graph.data)
    return <ResourceState error={graph.error} retry={graph.refresh} />;
  const { items, links, history } = graph.data;
  const source = Array.from(graph.data.raw_text);
  const byId = new Map(items.map((i) => [i.id, i]));
  return (
    <section aria-label="审核面板">
      <h2>提取结果</h2>
      <p>系统核对同一任务的强制时间上下界。内容、保密和交付范围等要求是否矛盾，请结合原文审核。</p>
      {error && <p role="alert">{error}</p>}
      {historical && <p>历史版本 · 只读</p>}
      <div className={styles.columns}>
        {[false, true].map((tasks) => (
          <section key={String(tasks)}>
            <h2>{tasks ? "任务与关联" : "事实与依据"}</h2>
            {items
              .filter((i) => (i.kind === "task") === tasks)
              .map((i) => (
                <Candidate
                  key={i.id + title(i)}
                  item={i}
                  source={source}
                  items={byId}
                  edges={links.filter((e) => e.to_id === i.id)}
                  write={write}
                  disabled={historical || busy}
                  hasAcceptedTarget={links.some((e) => e.from_id === i.id && e.relation === "applies_to" && e.state === "accepted")}
                  repeat={repeat}
                />
              ))}
            {!items.some((i) => (i.kind === "task") === tasks) && (
              <p className="muted">
                {tasks ? "原文没有明确指派任务。" : "没有独立事实。"}
              </p>
            )}
          </section>
        ))}
      </div>
      <details className="panel">
        <summary>审核记录（{history.length}）</summary>
        {history.map((h) => (
          <p key={h.id}>
            {new Date(h.created_at).toLocaleString()} ·{" "}
            {(
              {
                extracted_v2: "完成提取",
                edit_text: "修改文本",
                review_accepted: "接受候选或关联",
                review_rejected: "拒绝候选或关联",
                choose_evidence: "选择引文位置",
                date_none_applicable: "确认日期均不适用",
                defer_date: "暂缓具体时刻",
                answer_question: "记录澄清答复",
              } as Record<string, string>
            )[h.action] ?? h.action}{" "}
            · {h.actor_id}
          </p>
        ))}
      </details>
    </section>
  );
}
export function InboxDetail() {
  const { id } = useParams<{ id: string }>();
  const params = useSearchParams();
  const path = "/api/v2/inbox/" + id;
  const source = useResource<Source>(path);
  const router = useRouter();
  const choose = (bid: string) =>
    router.replace("/inbox/" + id + "?batch=" + encodeURIComponent(bid), {
      scroll: false,
    });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [legacy, setLegacy] = useState(false);
  const request = useRef<string | null>(null);
  const latest = source.data?.batches[0]?.id;
  const running =
    source.data?.attempts[0]?.status === "processing" &&
    !source.data?.attempts[0]?.expired;
  useEffect(() => {
    if (running) {
      const t = setTimeout(source.refresh, 2500);
      return () => clearTimeout(t);
    }
  }, [running, source.refresh, source.data]);
  async function extract() {
    setBusy(true);
    setError("");
    request.current ??= crypto.randomUUID();
    try {
      const run = await api<Attempt & { batch_id: string | null }>(
        path + "/extractions",
        {
          method: "POST",
          signal: AbortSignal.timeout(90000),
          body: JSON.stringify({
            request_id: request.current,
            base_batch_id: latest ?? null,
          }),
        },
      );
      request.current = null;
      if (run.batch_id) choose(run.batch_id);
    } catch (e) {
      setError((e as Error).message);
      request.current = null;
    } finally {
      source.refresh();
      setBusy(false);
    }
  }
  if (!source.data)
    return <ResourceState error={source.error} retry={source.refresh} />;
  if (source.data.source_protocol === 1 && legacy) return <LegacyInboxDetail />;
  const batch = params.get("batch") || latest;
  const { batches, attempts } = source.data;
  return (
    <>
      <Link className="back-link" href="/inbox">
        ← 返回收件箱
      </Link>
      <PageHeading
        eyebrow="INBOX"
        title="原文与审核"
        description="先核对事实与归属，再确认正式任务。"
      />
      <section className="panel">
        <h2>工作原文</h2>
        <p className="inbox-quote">{source.data.raw_text}</p>
        {source.data.source_protocol === 2 ? (
          <div className="actions">
            <Button disabled={busy || running} onClick={extract}>
              {busy || running
                ? "正在提取…"
                : latest
                  ? "重新提取为新版本"
                  : "提取建议"}
            </Button>
            <small>提取时将原文发送给已配置的模型服务。</small>
          </div>
        ) : source.data.source_protocol === 1 ? (
          <Button variant="outline" onClick={() => setLegacy(true)}>
            打开旧版审核
          </Button>
        ) : (
          <p role="alert">无法识别来源协议</p>
        )}
        {error && <p role="alert">{error}</p>}
        {attempts[0]?.error && <p role="alert">{attempts[0].error}</p>}
      </section>
      {batches.length > 0 && (
        <label>
          提取版本
          <select value={batch} onChange={(e) => choose(e.target.value)}>
            {batches.map((b) => (
              <option key={b.id} value={b.id}>
                第 {b.generation} 版{b.id === latest ? " · 当前" : ""}
              </option>
            ))}
          </select>
        </label>
      )}
      {batch && (
        <Batch
          key={batch}
          path={path + "/extractions/" + batch}
          historical={batch !== latest}
          repeat={batches.length > 1}
        />
      )}
      {attempts.length > 0 && (
        <details className="panel">
          <summary>提取请求记录</summary>
          {attempts.map((a) => (
            <p key={a.id}>
              第 {a.attempt} 次 · {a.model} ·{" "}
              {a.error ??
                (
                  {
                    completed: "完成",
                    processing: "处理中",
                    failed: "失败",
                  } as Record<string, string>
                )[a.status]}
            </p>
          ))}
        </details>
      )}
    </>
  );
}
