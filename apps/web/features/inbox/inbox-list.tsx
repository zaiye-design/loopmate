"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { useResource } from "@/lib/use-resource";
import { Button } from "@/components/ui/button";
import { PageHeading, ResourceState } from "@/components/shared/work-ui";

type Entry = { id: string; title: string; processing_status: string };
const labels: Record<string, string> = {
  pending: "待提取",
  failed: "提取失败",
  processing: "提取中",
  completed: "已提取",
};

export function InboxList() {
  const router = useRouter();
  const [offset, setOffset] = useState(0);
  const list = useResource<Entry[]>("/api/v2/inbox?offset=" + offset);
  const [raw, setRaw] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [duplicate, setDuplicate] = useState("");
  async function save() {
    setBusy(true);
    setError("");
    setDuplicate("");
    try {
      const result = await api<{ id: string; duplicate: boolean }>(
        "/api/v2/inbox",
        { method: "POST", body: JSON.stringify({ raw_text: raw }) },
      );
      if (result.duplicate) setDuplicate(result.id);
      else router.push("/inbox/" + result.id);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <PageHeading
        eyebrow="INBOX"
        title="智能收件箱"
        description="保存工作要求，逐条核对原文后再创建任务。"
      />
      <section className="panel">
        <label>
          工作原文
          <textarea
            rows={5}
            maxLength={16000}
            value={raw}
            onChange={(e) => {
              setRaw(e.target.value);
              setDuplicate("");
            }}
            placeholder="粘贴工作要求、会议记录或交付说明"
          />
        </label>
        <Button disabled={busy || !raw.trim()} onClick={save}>
          保存原文
        </Button>
        {duplicate && (
          <p role="status">
            这段原文已保存。
            <Link className="text-link" href={"/inbox/" + duplicate}>
              打开已有记录
            </Link>
          </p>
        )}
        {error && <p role="alert">{error}</p>}
      </section>
      <section className="panel">
        <h2>已保存的原文</h2>
        {list.data ? (
          list.data.length ? (
            list.data.map((row) => (
              <Link className="task-row" key={row.id} href={"/inbox/" + row.id}>
                <strong>{row.title}</strong>
                <small>{labels[row.processing_status]}</small>
              </Link>
            ))
          ) : (
            <p>本页暂无原文。</p>
          )
        ) : (
          <ResourceState error={list.error} retry={list.refresh} />
        )}
        <div className="actions">
          {offset > 0 && (
            <Button variant="outline" onClick={() => setOffset(offset - 25)}>
              上一页
            </Button>
          )}
          {list.data?.length === 25 && (
            <Button variant="outline" onClick={() => setOffset(offset + 25)}>
              下一页
            </Button>
          )}
        </div>
      </section>
    </>
  );
}
