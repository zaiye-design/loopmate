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
import type { Skill, Options } from "./shared";
import s from "./growth.module.css";

function Form({
  skill,
  saved,
}: {
  skill?: Skill;
  saved: (id: string) => void;
}) {
  const { write, busy, error } = useWrite();
  return (
    <form
      className={s.stack}
      onSubmit={(e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        void write<Skill>(
          skill ? "/skills/" + skill.id : "/skills",
          {
            name: f.get("name"),
            category: f.get("category") || null,
            description: f.get("description") || null,
          },
          (x) => saved(x.id),
          skill ? "PUT" : "POST",
        );
      }}
    >
      <div className={s.two}>
        <label>
          能力名称
          <input
            required
            maxLength={40}
            name="name"
            defaultValue={skill?.name}
          />
        </label>
        <label>
          能力分类
          <input
            name="category"
            maxLength={100}
            defaultValue={skill?.category ?? ""}
          />
        </label>
      </div>
      <label>
        能力描述
        <textarea
          name="description"
          maxLength={500}
          defaultValue={skill?.description ?? ""}
        />
      </label>
      <ErrorText message={error} />
      <div>
        <Button type="submit" disabled={busy}>
          保存能力
        </Button>
      </div>
    </form>
  );
}

function Profile({
  id,
  options,
  changed,
  removed,
}: {
  id: string;
  options: Options;
  changed: () => void;
  removed: () => void;
}) {
  const data = useResource<Skill>(root + "/skills/" + id);
  const { write, error, busy } = useWrite(),
    [aid, setAid] = useState("");
  if (!data.data)
    return <ResourceState error={data.error} retry={data.refresh} />;
  const skill = data.data;
  const refresh = () => {
    data.refresh();
    changed();
  };
  const actions: Record<string, string> = {
    accept_feedback: "采纳工作反馈",
    link_achievement: "关联工作成果",
    create_skill: "建立能力档案",
    edit_skill: "更新能力描述",
  };
  return (
    <div className={s.stack}>
      <section className={s.section}>
        <div className={s.meta}>
          {skill.category ?? "未分类"}
          <span className={s.tag}>{statusName[skill.status]}</span>
        </div>
        <h2>{skill.name}</h2>
        {skill.description && <p>{skill.description}</p>}
        <details>
          <summary>维护能力资料</summary>
          <Form skill={skill} saved={refresh} />
          {!skill.feedback.length && !skill.achievements.length && (
            <Button
              variant="outline"
              disabled={busy}
              onClick={() => {
                if (window.confirm("删除这项尚无证据的能力？"))
                  void write("/skills/" + id, undefined, removed, "DELETE");
              }}
            >
              删除能力
            </Button>
          )}
        </details>
      </section>
      <section className={s.section}>
        <h2>能力证据</h2>
        <Evidence skill={skill} />
        <div className={s.stack}>
          <Select
            label="添加成果证据"
            value={aid}
            options={options.achievements.filter(
              (x) => !skill.achievements.some((a) => a.id === x.id),
            )}
            onChange={setAid}
            empty="选择已有成果"
          />
          <div>
            <Button
              variant="outline"
              disabled={!aid || busy}
              onClick={() =>
                write(
                  "/skills/" + id + "/achievements/" + aid,
                  {},
                  () => {
                    setAid("");
                    refresh();
                  },
                  "PUT",
                )
              }
            >
              关联成果
            </Button>
          </div>
        </div>
        <ErrorText message={error} />
      </section>
      <section className={s.section}>
        <h2>发展记录</h2>
        {skill.history?.length ? (
          skill.history.map((e, i) => (
            <p key={i}>
              <small>{new Date(e.at).toLocaleString()}</small>　
              {actions[e.action] ?? e.action}
            </p>
          ))
        ) : (
          <p>暂无人工维护记录。</p>
        )}
      </section>
    </div>
  );
}

export function SkillsPage() {
  const list = useResource<Skill[]>(root + "/skills"),
    options = useResource<Options>(root + "/options");
  const search = useSearchParams(),
    router = useRouter();
  const create = search.get("new") === "1";
  const id = search.get("id") ?? list.data?.[0]?.id;
  return (
    <>
      <Header page="skills" />
      {list.data && options.data ? (
        <div className={s.grid}>
          <aside className={s.rail}>
            <h2>能力目录</h2>
            <Link href="/growth/skills?new=1">＋ 添加能力</Link>
            {list.data.map((x) => (
              <Link
                key={x.id}
                aria-current={!create && id === x.id}
                href={path("skills", x.id)}
              >
                {x.name}
                <small>{statusName[x.status]}</small>
              </Link>
            ))}
            {!list.data.length && <p>确认工作反馈也可建立能力记录。</p>}
          </aside>
          {!create && id ? (
            <Profile
              key={id}
              id={id}
              options={options.data}
              changed={list.refresh}
              removed={() => {
                list.refresh();
                router.push("/growth/skills");
              }}
            />
          ) : (
            <section className={s.section}>
              <h2>建立能力档案</h2>
              <Form
                saved={(sid) => {
                  list.refresh();
                  router.push(path("skills", sid));
                }}
              />
            </section>
          )}
        </div>
      ) : (
        <ResourceState
          error={list.error || options.error}
          retry={() => {
            list.refresh();
            options.refresh();
          }}
        />
      )}
    </>
  );
}
