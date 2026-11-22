"use client";
import { useEffect, useState, useCallback } from "react";
import { requestHealth } from "@/lib/api";
import { Button } from "@/components/ui/button";
type State = { label: string; ok: boolean | null };
export function ConnectionStatus() {
  const [states, setStates] = useState<State[]>([
    { label: "等待检查", ok: null },
    { label: "等待检查", ok: null },
  ]);
  const [busy, setBusy] = useState(false);
  const check = useCallback(async () => {
    setBusy(true);
    setStates([
      { label: "检查中…", ok: null },
      { label: "检查中…", ok: null },
    ]);
    const result = await Promise.all(
      ["/health", "/health/db"].map(async (path) => {
        try {
          await requestHealth(path);
          return { label: "已连接", ok: true };
        } catch (e) {
          return {
            label: e instanceof Error ? e.message : "连接失败",
            ok: false,
          };
        }
      }),
    );
    setStates(result);
    setBusy(false);
  }, []);
  useEffect(() => {
    const timer = setTimeout(() => {
      void check();
    }, 0);
    return () => clearTimeout(timer);
  }, [check]);
  return (
    <section className="connections">
      <div className="section-heading">
        <div>
          <p className="eyebrow">WORKSPACE CONNECTION</p>
          <h2>工作空间连接</h2>
        </div>
        <Button variant="outline" onClick={() => void check()} disabled={busy}>
          {busy ? "检查中…" : "重新检查"}
        </Button>
      </div>
      <div className="status-grid" aria-live="polite">
        {states.map((state, i) => (
          <div className="status-card" key={i}>
            <span
              className={`dot ${state.ok === true ? "online" : state.ok === false ? "offline" : ""}`}
            />
            <div>
              <strong>{i === 0 ? "API 服务" : "数据库"}</strong>
              <p data-testid={i === 0 ? "api-status" : "db-status"}>
                {state.label}
              </p>
            </div>
            <span className="status-icon">{i === 0 ? "↔" : "▤"}</span>
          </div>
        ))}
      </div>
      <p className="caption">
        状态来自实时连接检查。数据库检查执行真实查询，未连接时不会显示成功。
      </p>
    </section>
  );
}
