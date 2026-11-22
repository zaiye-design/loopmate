"use client";
import { useState } from "react";
import { Plus } from "lucide-react";
import { useResource } from "@/lib/use-resource";
import { Project, PageData, projectStates, priorities } from "@/lib/types";
import { Button } from "@/components/ui/button";
import {
  PageHeading,
  ProjectCard,
  ResourceState,
  Empty,
  Pagination,
} from "@/components/shared/work-ui";
import { Modal } from "@/components/shared/modal";
import { ProjectForm } from "./project-form";
export function ProjectList() {
  const [status, setStatus] = useState("");
  const [priority, setPriority] = useState("");
  const [offset, setOffset] = useState(0);
  const [create, setCreate] = useState(false);
  const query = new URLSearchParams({ limit: "20", offset: String(offset) });
  if (status) query.set("status", status);
  if (priority) query.set("priority", priority);
  const { data, error, refresh } = useResource<PageData<Project>>(
    "/api/projects?" + query,
  );
  return (
    <>
      <PageHeading
        eyebrow="PROJECTS"
        title="项目管理"
        description="让目标有方向，让每一步行动都有归属。"
        action={
          <Button onClick={() => setCreate(true)}>
            <Plus size={17} />
            新建项目
          </Button>
        }
      />
      <div className="toolbar">
        <label>
          项目状态
          <select
            value={status}
            onChange={(e) => {
              setStatus(e.target.value);
              setOffset(0);
            }}
          >
            <option value="">全部状态</option>
            {Object.entries(projectStates).map(([k, v]) => (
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
      {!data ? (
        <ResourceState error={error} retry={refresh} />
      ) : (
        <>
          {data.items.length ? (
            <div className="project-grid">
              {data.items.map((p) => (
                <ProjectCard project={p} key={p.id} />
              ))}
            </div>
          ) : (
            <div className="panel">
              <Empty
                text="还没有符合条件的项目"
                hint="创建第一个项目，把目标变成可执行的计划。"
              />
            </div>
          )}
          <Pagination offset={offset} total={data.total} onChange={setOffset} />
        </>
      )}
      {create && (
        <Modal title="新建项目" onClose={() => setCreate(false)}>
          <ProjectForm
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
