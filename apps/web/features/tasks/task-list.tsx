"use client";
import Link from "next/link";
import { useState } from "react";
import { Plus, Search } from "lucide-react";
import { api } from "@/lib/api";
import { useResource } from "@/lib/use-resource";
import {
  Task,
  PageData,
  taskStates,
  priorities,
  formatTime,
} from "@/lib/types";
import { Button } from "@/components/ui/button";
import {
  PageHeading,
  Badge,
  ResourceState,
  Empty,
  Pagination,
} from "@/components/shared/work-ui";
import { Modal } from "@/components/shared/modal";
import { TaskForm } from "./task-form";
export function TaskList() {
  const [status, setStatus] = useState("");
  const [priority, setPriority] = useState("");
  const [q, setQ] = useState("");
  const [offset, setOffset] = useState(0);
  const [create, setCreate] = useState(false);
  const [edit, setEdit] = useState<Task | undefined>();
  const [actionError, setActionError] = useState("");
  const [busy, setBusy] = useState("");
  const query = new URLSearchParams({ limit: "20", offset: String(offset), q });
  if (status) query.set("status", status);
  if (priority) query.set("priority", priority);
  const { data, error, refresh } = useResource<PageData<Task>>(
    "/api/tasks?" + query,
  );
  async function complete(task: Task) {
    setBusy(task.id);
    setActionError("");
    try {
      await api("/api/tasks/" + task.id, {
        method: "PATCH",
        body: JSON.stringify({
          status: task.status === "done" ? "todo" : "done",
        }),
      });
      refresh();
    } catch (e) {
      setActionError((e as Error).message);
    } finally {
      setBusy("");
    }
  }
  return (
    <>
      <PageHeading
        eyebrow="TASKS"
        title="任务管理"
        description="专注下一步，把重要的事情一件件完成。"
        action={
          <Button onClick={() => setCreate(true)}>
            <Plus size={17} />
            新建任务
          </Button>
        }
      />
      <div className="toolbar">
        <label className="search-field">
          <span>
            <Search size={15} />
            搜索任务
          </span>
          <input
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setOffset(0);
            }}
            placeholder="搜索标题或描述"
          />
        </label>
        <label>
          任务状态
          <select
            value={status}
            onChange={(e) => {
              setStatus(e.target.value);
              setOffset(0);
            }}
          >
            <option value="">全部状态</option>
            {Object.entries(taskStates).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <label>
          优先级
          <select
            value={priority}
            onChange={(e) => {
              setPriority(e.target.value);
              setOffset(0);
            }}
          >
            <option value="">全部优先级</option>
            {Object.entries(priorities).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
      </div>
      {actionError && (
        <p role="alert" className="error">
          {actionError}
        </p>
      )}
      {!data ? (
        <ResourceState error={error} retry={refresh} />
      ) : (
        <>
          <div className="panel table-panel">
            {data.items.length ? (
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>任务</th>
                      <th>状态</th>
                      <th>优先级</th>
                      <th>截止时间</th>
                      <th>操作</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.items.map((task) => (
                      <tr key={task.id}>
                        <td>
                          <Link
                            className="table-title"
                            href={"/tasks/" + task.id}
                          >
                            {task.title}
                          </Link>
                          <small>{task.description || "暂无描述"}</small>
                        </td>
                        <td>
                          <Badge value={task.status} />
                        </td>
                        <td>
                          <Badge kind="priority" value={task.priority} />
                        </td>
                        <td>{formatTime(task.due_at)}</td>
                        <td>
                          <div className="actions">
                            <Button
                              variant="ghost"
                              onClick={() => setEdit(task)}
                            >
                              编辑
                            </Button>
                            <Button
                              variant="outline"
                              disabled={busy === task.id}
                              onClick={() => complete(task)}
                            >
                              {task.status === "done" ? "重新打开" : "完成"}
                            </Button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <Empty
                text="暂无符合条件的任务"
                hint="创建一项任务，或调整搜索和筛选条件。"
              />
            )}
          </div>
          <Pagination offset={offset} total={data.total} onChange={setOffset} />
        </>
      )}
      {(create || edit) && (
        <Modal
          title={edit ? "编辑任务" : "新建任务"}
          onClose={() => {
            setCreate(false);
            setEdit(undefined);
          }}
        >
          <TaskForm
            task={edit}
            onSaved={() => {
              setCreate(false);
              setEdit(undefined);
              refresh();
            }}
            onCancel={() => {
              setCreate(false);
              setEdit(undefined);
            }}
          />
        </Modal>
      )}
    </>
  );
}
