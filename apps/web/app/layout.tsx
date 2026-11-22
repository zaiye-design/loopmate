import type { Metadata } from "next";
import { Suspense } from "react";
import "./globals.css";
import { AuthProvider } from "@/components/shared/auth-provider";
import { AppShell } from "@/components/shared/app-shell";
export const metadata: Metadata = {
  title: "LoopMate · 工作与成长",
  description: "让每一份努力，都有迹可循。",
};
export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="zh-CN">
      <body>
        <AuthProvider>
          <Suspense
            fallback={<div className="full-state">正在打开工作空间…</div>}
          >
            <AppShell>{children}</AppShell>
          </Suspense>
        </AuthProvider>
      </body>
    </html>
  );
}
