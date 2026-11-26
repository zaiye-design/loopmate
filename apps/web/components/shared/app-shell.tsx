"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  LayoutDashboard,
  Inbox,
  FolderKanban,
  ListTodo,
  Award,
  Sprout,
  LogOut,
  ArrowUpRight,
  CircleDot,
} from "lucide-react";
import { useAuth } from "./auth-provider";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
const links = [
  { href: "/dashboard", label: "工作台", icon: LayoutDashboard },
  { href: "/inbox", label: "智能收件箱", icon: Inbox },
  { href: "/projects", label: "项目管理", icon: FolderKanban },
  { href: "/tasks", label: "任务管理", icon: ListTodo },
  { href: "/achievements", label: "成果档案", icon: Award },
  { href: "/growth/feedback", label: "成长智能", icon: Sprout },
];
export function AppShell({ children }: { children: React.ReactNode }) {
  const { user, loading, error, setUser, retry } = useAuth();
  const path = usePathname();
  const router = useRouter();
  const [logoutError, setLogoutError] = useState("");
  const [busy, setBusy] = useState(false);
  const publicPage = path === "/login";
  useEffect(() => {
    if (!loading && !user && !error && !publicPage) router.replace("/login");
  }, [loading, user, error, publicPage, router]);
  if (publicPage) return <>{children}</>;
  if (loading)
    return (
      <div className="full-state" role="status">
        正在打开你的工作空间…
      </div>
    );
  if (error)
    return (
      <div className="full-state">
        <p role="alert">{error}</p>
        <Button onClick={retry}>重新连接</Button>
      </div>
    );
  if (!user) return <div className="full-state">正在前往登录页…</div>;
  async function logout() {
    setBusy(true);
    setLogoutError("");
    try {
      await api("/api/auth/logout", { method: "POST" });
      setUser(null);
      router.replace("/login");
    } catch (e) {
      setLogoutError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <Link className="brand" href="/dashboard">
          <CircleDot size={29} />
          LoopMate<span>•</span>
        </Link>
        <div className="workspace-label">
          <span className="avatar">{user.display_name.slice(0, 1)}</span>
          <div>
            <strong>{user.workspace.name}</strong>
            <small>私人工作空间</small>
          </div>
        </div>
        <p className="nav-label">我的工作</p>
        <nav aria-label="主导航">
          {links.map(({ href, label, icon: Icon }) => (
            <Link
              href={href}
              key={href}
              className={
                path.startsWith(href) || (path.startsWith("/growth/") && href === "/growth/feedback") || (path === "/" && href === "/dashboard")
                  ? "active"
                  : ""
              }
            >
              <Icon size={19} />
              {label}
            </Link>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="quote">
            把每一步行动，
            <br />
            变成看得见的进步。
            <ArrowUpRight size={24} />
          </div>
          <div className="user-line">
            <span className="avatar">{user.display_name.slice(0, 1)}</span>
            <div>
              <strong>{user.display_name}</strong>
              <small>{user.email}</small>
            </div>
          </div>
          <Button variant="ghost" disabled={busy} onClick={logout}>
            <LogOut size={15} />
            {busy ? "正在退出…" : "退出登录"}
          </Button>
          {logoutError && (
            <p role="alert" className="error">
              {logoutError}
            </p>
          )}
        </div>
      </aside>
      <main className="main-content">
        <div className="topbar">
          <span>
            我的空间 <span className="slash">/</span>{" "}
            {path.startsWith("/growth/") ? "成长智能" : links.find((l) => path.startsWith(l.href))?.label || "工作台"}
          </span>
          <span className="private-badge">● 私人空间</span>
        </div>
        <div className="page-content">{children}</div>
        <footer>
          LoopMate <span>让工作有条理，让成长有迹可循。</span>
        </footer>
      </main>
    </div>
  );
}
