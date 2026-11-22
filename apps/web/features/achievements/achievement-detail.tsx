"use client";
import Link from "next/link";
import { useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { Award, Upload, FileText } from "lucide-react";
import { api } from "@/lib/api";
import { useResource } from "@/lib/use-resource";
import { formatTime } from "@/lib/types";
import { Button } from "@/components/ui/button";
import {
  PageHeading,
  ResourceState,
  Empty,
  TaskRows,
} from "@/components/shared/work-ui";
import { Modal } from "@/components/shared/modal";
import { AchievementForm } from "./achievement-form";
import { AchievementRecord, states } from "./types";
function inputOf(a: AchievementRecord, status: string) {
  return {
    title: a.title,
    description: a.description,
    project_id: a.project_id,
    task_ids: a.task_ids,
    tags: a.tags,
    completed_at: a.completed_at,
    achievement_type: a.achievement_type,
    status,
    situation: a.situation,
    responsibility: a.responsibility,
    action: a.action,
    result: a.result,
    impact_summary: a.impact_summary,
  };
}
export function AchievementDetail() {
  const { id } = useParams<{ id: string }>(),
    router = useRouter();
  const {
    data: a,
    error,
    refresh,
  } = useResource<AchievementRecord>("/api/achievements/" + id);
  const [edit, setEdit] = useState(false),
    [busy, setBusy] = useState(false),
    [message, setMessage] = useState("");
  async function change(status: string) {
    if (!a) return;
    if (
      status === "confirmed" &&
      !window.confirm(
        "确认这些内容来自你的实际工作？此操作将让成果显示在工作台。",
      )
    )
      return;
    setBusy(true);
    setMessage("");
    try {
      await api("/api/achievements/" + id, {
        method: "PATCH",
        body: JSON.stringify(inputOf(a, status)),
      });
      refresh();
    } catch (e) {
      setMessage((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function remove(eid?: string) {
    if (
      !window.confirm(
        eid ? "删除此附件？" : "删除成果及全部附件？项目和任务会保留。",
      )
    )
      return;
    setBusy(true);
    setMessage("");
    try {
      await api(
        "/api/achievements/" + id + (eid ? "/attachments/" + eid : ""),
        { method: "DELETE" },
      );
      if (eid) refresh();
      else router.push("/achievements");
    } catch (e) {
      setMessage((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function upload(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    event.target.value = "";
    if (file.size > 10 * 1024 * 1024) {
      setMessage("文件不能超过 10 MB");
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      await api(
        "/api/achievements/" +
          id +
          "/attachments?filename=" +
          encodeURIComponent(file.name),
        {
          method: "POST",
          headers: { "Content-Type": "application/octet-stream" },
          body: file,
          signal: AbortSignal.timeout(60000),
        },
      );
      refresh();
    } catch (e) {
      setMessage((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  if (!a) return <ResourceState error={error} retry={refresh} />;
  return (
    <>
      <Link href="/achievements" className="back-link">
        ← 返回成果档案
      </Link>
      <PageHeading
        eyebrow="YOUR VERIFIED WORK"
        title={a.title}
        description="由你记录与确认，保留真实工作和证据。"
        action={
          <div className="actions">
            <Button variant="outline" onClick={() => setEdit(true)}>
              编辑成果
            </Button>
            {a.status !== "confirmed" && a.status !== "archived" && (
              <Button disabled={busy} onClick={() => change("confirmed")}>
                确认成果
              </Button>
            )}
            <Button
              variant="outline"
              disabled={busy}
              onClick={() =>
                change(a.status === "archived" ? "draft" : "archived")
              }
            >
              {a.status === "archived" ? "恢复为草稿" : "归档成果"}
            </Button>
          </div>
        }
      />
      {message && (
        <p role="alert" className="error">
          {message}
        </p>
      )}
      <section className="panel">
        <div className="spread">
          <h2>
            <Award size={18} /> 成果概况
          </h2>
          <span className={"badge " + a.status}>{states[a.status]}</span>
        </div>
        <p className="description">{a.description || "暂无描述"}</p>
        <div className="detail-meta">
          <div>
            <small>成果类型</small>
            {a.achievement_type}
          </div>
          <div>
            <small>完成时间</small>
            {formatTime(a.completed_at)}
          </div>
          <div>
            <small>所属项目</small>
            {a.project ? (
              <Link className="text-link" href={"/projects/" + a.project.id}>
                {a.project.name} ↗
              </Link>
            ) : (
              "独立成果"
            )}
          </div>
          <div>
            <small>用户确认时间</small>
            {formatTime(a.confirmed_at)}
          </div>
          <div>
            <small>更新时间</small>
            {formatTime(a.updated_at)}
          </div>
        </div>
        <div className="tag-list">
          {a.tags.map((t) => (
            <span className="badge" key={t}>
              {t}
            </span>
          ))}
        </div>
        {[
          ["工作背景", a.situation],
          ["我的职责", a.responsibility],
          ["实际行动", a.action],
          ["可验证结果", a.result],
          ["影响描述", a.impact_summary],
        ]
          .filter(([, v]) => v)
          .map(([label, value]) => (
            <div key={label}>
              <h2>{label}</h2>
              <p className="description">{value}</p>
            </div>
          ))}
      </section>
      <section className="panel">
        <h2>关联任务</h2>
        <TaskRows items={a.tasks} />
      </section>
      <section className="panel">
        <div className="section-heading">
          <h2>交付物与证据 · {a.attachments.length}</h2>
          {a.status !== "archived" && (
            <label className="upload-button">
              <Upload size={16} />
              {busy ? "处理中…" : "上传证据"}
              <input
                type="file"
                aria-label="上传证据附件"
                accept=".png,.jpg,.jpeg,.webp,.pdf,.docx,.xlsx"
                disabled={busy}
                onChange={upload}
              />
            </label>
          )}
        </div>
        <p className="small muted">
          图片（PNG/JPEG/WebP）、PDF、DOCX、XLSX，单个文件不超过 10
          MB。附件仅在你的空间内可访问。Office 文件下载后查看。
        </p>
        {a.attachments.length ? (
          <div className="evidence-list">
            {a.attachments.map((file) => (
              <div className="evidence-row" key={file.id}>
                <FileText size={24} />
                <div>
                  <strong>{file.name}</strong>
                  <small>
                    {Math.ceil(file.size_bytes / 1024)} KB ·{" "}
                    {formatTime(file.created_at)}
                  </small>
                </div>
                <div className="actions">
                  {(file.media_type.startsWith("image/") ||
                    file.media_type === "application/pdf") && (
                    <a
                      className="text-link"
                      href={
                        "/backend/api/achievements/" +
                        id +
                        "/attachments/" +
                        file.id +
                        "?preview=true"
                      }
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      查看
                    </a>
                  )}
                  <a
                    className="text-link"
                    href={
                      "/backend/api/achievements/" +
                      id +
                      "/attachments/" +
                      file.id
                    }
                  >
                    下载
                  </a>
                  <Button
                    variant="destructive"
                    disabled={busy}
                    onClick={() => remove(file.id)}
                  >
                    删除附件
                  </Button>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <Empty
            text="为成果补充真实证据"
            hint="可以上传方案文档、交付截图、分析报告或其他实际工作材料。"
          />
        )}
      </section>
      <Button variant="destructive" disabled={busy} onClick={() => remove()}>
        删除成果
      </Button>
      {edit && (
        <Modal title="编辑成果" onClose={() => setEdit(false)}>
          <AchievementForm
            item={a}
            onCancel={() => setEdit(false)}
            onSaved={() => {
              setEdit(false);
              refresh();
            }}
          />
        </Modal>
      )}
    </>
  );
}
