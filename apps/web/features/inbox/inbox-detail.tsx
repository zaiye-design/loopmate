"use client";
import { useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { PageHeading, ResourceState } from "@/components/shared/work-ui";
import { api } from "@/lib/api";
import { useResource } from "@/lib/use-resource";

const kinds = {
  task: "候选任务",
  background: "工作背景",
  date: "日期",
  constraint: "约束",
};
type Item = {
  id: string;
  kind: keyof typeof kinds;
  suggestion: string;
  quote: string;
  state: string;
  reviewed_text: string | null;
  task_id: string | null;
};
type Detail = { raw_text: string; processing_status: string; items: Item[] };

function Review({ item, path }: { item: Item; path: string }) {
  const [result, setResult] = useState(item);
  const [text, setText] = useState(item.reviewed_text ?? item.suggestion);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function decide(state: string) {
    setBusy(true);
    setError("");
    try {
      setResult(
        await api<Item>(path + "/items/" + item.id + "/review", {
          method: "POST",
          body: JSON.stringify({ state, text }),
        }),
      );
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="panel">
      <h3>{kinds[item.kind]}</h3>
      <blockquote className="inbox-quote">{item.quote}</blockquote>
      {result.state === "pending" ? (
        <>
          <label>
            审核内容
            <input
              maxLength={200}
              value={text}
              disabled={busy}
              onChange={(e) => setText(e.target.value)}
            />
          </label>
          <div className="actions">
            <Button
              disabled={busy || !text.trim()}
              onClick={() => decide("accepted")}
            >
              {item.kind === "task" ? "确认并创建任务" : "接受"}
            </Button>
            <Button
              variant="outline"
              disabled={busy || !text.trim()}
              onClick={() => decide("rejected")}
            >
              拒绝
            </Button>
          </div>
        </>
      ) : (
        <p>
          {result.state === "accepted" ? "已接受" : "已拒绝"} ·{" "}
          {result.reviewed_text}{" "}
          {result.task_id && (
            <Link className="text-link" href={"/tasks/" + result.task_id}>
              查看任务
            </Link>
          )}
        </p>
      )}
      {error && <p role="alert">{error}</p>}
    </section>
  );
}

export function LegacyInboxDetail() {
  const { id } = useParams<{ id: string }>();
  const path = "/api/inbox/" + id;
  const detail = useResource<Detail>(path);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function extract() {
    setBusy(true);
    setError("");
    try {
      await api(path + "/extract", {
        method: "POST",
        signal: AbortSignal.timeout(60000),
      });
      detail.refresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  if (!detail.data)
    return <ResourceState error={detail.error} retry={detail.refresh} />;
  const data = detail.data;
  return (
    <>
      <Link className="back-link" href="/inbox">
        ← 返回收件箱
      </Link>
      <PageHeading
        eyebrow="INBOX"
        title="原文与审核"
        description="保留原始要求，核对每条建议的出处。"
      />
      <section className="panel">
        <h2>工作原文</h2>
        <p className="inbox-quote">{data.raw_text}</p>
        {data.processing_status !== "completed" && (
          <>
            <p>点击提取会将这段原文发送给工作空间配置的模型服务。</p>
            <Button disabled={busy} onClick={extract}>
              {busy
                ? "正在提取…"
                : data.processing_status === "failed"
                  ? "重新提取"
                  : "提取建议"}
            </Button>
          </>
        )}
        {error && <p role="alert">{error}</p>}
      </section>
      {data.processing_status === "completed" && (
        <>
          <h2>提取结果</h2>
          {!data.items.length && <p>模型未找到有原文依据的建议。</p>}
          {data.items.map((item) => (
            <Review key={item.id} item={item} path={path} />
          ))}
        </>
      )}
    </>
  );
}
