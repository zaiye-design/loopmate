"use client";
import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import { CircleDot, ArrowRight, Check } from "lucide-react";
import { api } from "@/lib/api";
import { User } from "@/lib/types";
import { useAuth } from "@/components/shared/auth-provider";
import { Button } from "@/components/ui/button";
export default function LoginPage() {
  const [register, setRegister] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const { user, setUser } = useAuth();
  const router = useRouter();
  useEffect(() => {
    if (user) router.replace("/dashboard");
  }, [user, router]);
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    const form = new FormData(event.currentTarget);
    const body = {
      email: form.get("email"),
      password: form.get("password"),
      ...(register ? { display_name: form.get("display_name") } : {}),
    };
    try {
      setUser(
        await api<User>(`/api/auth/${register ? "register" : "login"}`, {
          method: "POST",
          body: JSON.stringify(body),
        }),
      );
      router.replace("/dashboard");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="auth-page">
      <section className="auth-story">
        <div className="brand">
          <CircleDot />
          LoopMate<span>•</span>
        </div>
        <div>
          <p className="eyebrow">YOUR WORK. YOUR GROWTH.</p>
          <h1>
            把日常的努力，
            <br />
            变成清晰的<span>进步。</span>
          </h1>
          <p>
            一个属于你的工作空间。
            <br />
            理清项目，推进任务，留住每一次真实的成长。
          </p>
          <div className="auth-promises">
            {[
              "让目标与行动连接",
              "专注当下，稳步推进",
              "每份成果，都有迹可循",
            ].map((x) => (
              <div key={x}>
                <Check size={17} />
                {x}
              </div>
            ))}
          </div>
        </div>
        <small>目标 → 任务 → 执行 → 成果</small>
      </section>
      <section className="auth-form-wrap">
        <div className="auth-form">
          <p className="eyebrow">开启你的工作闭环</p>
          <h2>{register ? "创建你的空间" : "欢迎回来"}</h2>
          <p className="muted">
            {register
              ? "注册后，将自动为你创建私人工作空间。"
              : "登录 LoopMate，继续推进重要的事。"}
          </p>
          <form onSubmit={submit} key={String(register)}>
            {register && (
              <label>
                你的称呼
                <input
                  name="display_name"
                  required
                  maxLength={80}
                  autoComplete="nickname"
                  placeholder="我们该如何称呼你"
                />
              </label>
            )}
            <label>
              邮箱
              <input
                name="email"
                type="email"
                required
                maxLength={254}
                autoComplete="email"
                placeholder="you@example.com"
              />
            </label>
            <label>
              密码
              <input
                name="password"
                type="password"
                required
                minLength={10}
                maxLength={128}
                autoComplete={register ? "new-password" : "current-password"}
                placeholder="至少 10 个字符"
              />
            </label>
            {error && (
              <p role="alert" className="error">
                {error}
              </p>
            )}
            <Button className="full-button" type="submit" disabled={busy}>
              {busy ? "正在处理…" : register ? "注册并进入工作空间" : "登录"}
              <ArrowRight size={17} />
            </Button>
          </form>
          <p className="auth-switch">
            {register ? "已有账号？" : "第一次来到这里？"}
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                setRegister(!register);
                setError("");
              }}
            >
              {register ? "返回登录" : "注册账号"}
            </button>
          </p>
          <p className="privacy-note">
            你的项目和任务仅在自己的工作空间中可见。
          </p>
        </div>
      </section>
    </div>
  );
}
