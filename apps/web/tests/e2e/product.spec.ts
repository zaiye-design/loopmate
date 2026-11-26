import { test, expect, Page } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { spawnSync } from "node:child_process";
import path from "node:path";
const emails: string[] = [];
const password = "E2E-only-" + randomUUID();
async function register(page: Page) {
  const email = "e2e-" + randomUUID() + "@loopmate.test";
  emails.push(email);
  await page.goto("/login");
  await page.getByRole("button", { name: "注册账号", exact: true }).click();
  await page.getByLabel("你的称呼").fill("林小满（自动化测试）");
  await page.getByLabel("邮箱", { exact: true }).fill(email);
  await page.getByLabel("密码", { exact: true }).fill(password);
  await page
    .getByRole("button", { name: "注册并进入工作空间", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "你好，林小满（自动化测试）。" }),
  ).toBeVisible();
  return email;
}
test("收件箱保存原文、刷新与重复导入", async ({ page }) => {
  await register(page);
  await page.getByRole("link", { name: "智能收件箱" }).click();
  const raw = "请在周五前交付周报，保留客户原文。";
  await page.getByLabel("工作原文").fill(raw);
  await page.getByRole("button", { name: "保存原文" }).click();
  await expect(page.getByRole("heading", { name: "原文与审核" })).toBeVisible();
  await expect(page.getByRole("paragraph").filter({ hasText: raw })).toHaveText(raw);
  await page.reload();
  await expect(page.getByRole("button", { name: "提取建议" })).toBeVisible();
  await page.getByRole("link", { name: "返回收件箱" }).click();
  await page.getByLabel("工作原文").fill(raw);
  await page.getByRole("button", { name: "保存原文" }).click();
  await expect(page.getByRole("link", { name: "打开已有记录" })).toBeVisible();
});
test.afterAll(() => {
  if (emails.length) {
    const result = spawnSync(
      process.env.LOOPMATE_PYTHON ||
        "D:/Program/Miniconda/envs/loopmate/python.exe",
      [path.resolve("../../services/api/tests/cleanup_e2e.py")],
      { input: JSON.stringify(emails), encoding: "utf8" },
    );
    if (result.status !== 0)
      throw new Error("E2E cleanup failed: " + result.stderr);
    console.log(result.stdout);
  }
});
test("注册、项目与任务 CRUD、真实工作台、退出与持久登录", async ({
  page, baseURL,
}, testInfo) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const email = await register(page);
  const headers = { Origin: new URL("/", baseURL).origin, "X-LoopMate-Request": "1" };
  await page.getByRole("link", { name: "项目管理", exact: true }).click();
  await page.getByRole("button", { name: "新建项目", exact: true }).click();
  let modal = page.getByRole("dialog", { name: "新建项目" });
  await modal
    .getByLabel("项目名称", { exact: true })
    .fill("入职 30 天成长计划");
  await modal
    .getByLabel("项目描述")
    .fill("完成团队调研，整理工作方法，交付第一份方案。");
  await modal.getByLabel("项目状态").selectOption("active");
  await modal.getByLabel("优先级").selectOption("high");
  await modal.getByLabel("开始日期").fill("2026-11-15");
  await modal.getByLabel("截止日期").fill("2026-12-15");
  await modal.getByRole("button", { name: "创建项目", exact: true }).click();
  await expect(modal).not.toBeVisible();
  await page
    .getByRole("link")
    .filter({ has: page.getByRole("heading", { name: "入职 30 天成长计划" }) })
    .click();
  await expect(page.getByRole("heading", { name: "项目概况" })).toBeVisible();
  const projectId = page.url().split("/").at(-1)!;
  await page.getByRole("button", { name: "编辑项目", exact: true }).click();
  modal = page.getByRole("dialog", { name: "编辑项目" });
  await modal.getByLabel("项目名称").fill("入职成长计划");
  await modal.getByRole("button", { name: "保存修改" }).click();
  await expect(
    page.getByRole("heading", { name: "入职成长计划", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "新建任务", exact: true }).click();
  modal = page.getByRole("dialog", { name: "新建任务" });
  await modal.getByLabel("任务标题").fill("整理团队访谈纪要");
  await modal.getByLabel("任务描述").fill("梳理团队协作流程和下一步行动。");
  await modal.getByLabel("优先级").selectOption("high");
  await modal.getByLabel("截止时间").fill("2026-12-01T18:00");
  await modal.getByRole("button", { name: "创建任务", exact: true }).click();
  await expect(modal).not.toBeVisible();
  await page.getByRole("link").filter({ hasText: "整理团队访谈纪要" }).click();
  await expect(
    page.getByRole("heading", { name: "整理团队访谈纪要", exact: true }),
  ).toBeVisible();
  const taskId = page.url().split("/").at(-1)!;
  await page.getByRole("button", { name: "编辑任务", exact: true }).click();
  modal = page.getByRole("dialog", { name: "编辑任务" });
  await modal.getByLabel("任务标题").fill("交付团队访谈纪要");
  await modal.getByLabel("任务状态").selectOption("in_progress");
  await modal.getByRole("button", { name: "保存修改" }).click();
  await expect(
    page.getByRole("heading", { name: "交付团队访谈纪要" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "完成任务", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "重新打开", exact: true }),
  ).toBeVisible();
  await page.getByRole("link", { name: "查看关联项目 ↗" }).click();
  await expect(page.locator(".progress-panel>strong")).toHaveText("100%");
  await page.screenshot({
    path: testInfo.outputPath("project-detail.png"),
    fullPage: true,
  });
  // Additional labelled fixtures go through the real API, not UI response mocks.
  const now = new Date();
  const due = new Date(now.getTime() + 2 * 3600000).toISOString();
  for (const item of [
    {
      title: "提交首版产品方案",
      status: "in_progress",
      priority: "high",
      due_at: due,
    },
    {
      title: "跟进设计评审反馈",
      status: "waiting",
      priority: "medium",
      due_at: new Date(now.getTime() + 2 * 86400000).toISOString(),
    },
    {
      title: "补充竞品分析结论",
      status: "todo",
      priority: "urgent",
      due_at: new Date(now.getTime() - 86400000).toISOString(),
    },
  ]) {
    const r = await page.request.post("/backend/api/tasks", {
      headers,
      data: { ...item, project_id: projectId },
    });
    expect(r.status()).toBe(201);
  }
  await page.getByRole("link", { name: "工作台", exact: true }).click();
  await expect(
    page.locator(".stat-card").filter({ hasText: "已完成" }).locator("strong"),
  ).toHaveText("1");
  await expect(
    page.locator(".stat-card").filter({ hasText: "已逾期" }).locator("strong"),
  ).toHaveText("1");
  await page.screenshot({
    path: testInfo.outputPath("dashboard.png"),
    fullPage: true,
  });
  await page.getByRole("link", { name: "任务管理", exact: true }).click();
  await expect(page).toHaveURL(/\/tasks$/);
  await expect(page.getByRole("heading", {name:"任务管理",exact:true})).toBeVisible();
  await page.getByLabel("搜索任务").fill("交付团队");
  await page.getByLabel("任务状态").selectOption("done");
  await expect(
    page.getByRole("link", { name: "交付团队访谈纪要", exact: true }),
  ).toBeVisible();
  await page
    .getByRole("link", { name: "交付团队访谈纪要", exact: true })
    .click();
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "删除任务", exact: true }).click();
  await expect(page).toHaveURL(/\/tasks$/);
  const missing = await page.request.get("/backend/api/tasks/" + taskId);
  expect(missing.status()).toBe(404);
  await page.goto("/projects/" + projectId);
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "归档项目", exact: true }).click();
  await expect(page.getByText("已归档", { exact: true })).toBeVisible();
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "入职成长计划", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "退出登录", exact: true }).click();
  await expect(page.getByRole("heading", { name: "欢迎回来" })).toBeVisible();
  expect((await page.request.get("/backend/api/auth/me")).status()).toBe(401);
  await page.getByLabel("邮箱", { exact: true }).fill(email);
  await page.getByLabel("密码", { exact: true }).fill("wrong-password");
  await page.getByRole("button", { name: "登录", exact: true }).click();
  await expect(page.locator("p[role=alert]")).toHaveText("邮箱或密码不正确");
  await page.getByLabel("密码", { exact: true }).fill(password);
  await page.getByRole("button", { name: "登录", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "你好，林小满（自动化测试）。" }),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "你好，林小满（自动化测试）。" }),
  ).toBeVisible();
  expect(errors).toEqual([]);
});
test("移动端、空状态、真实错误提示与重试", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/login");
  await page.screenshot({
    path: testInfo.outputPath("login-mobile.png"),
    fullPage: true,
  });
  await register(page);
  await expect(page.getByText("还没有进行中的项目")).toBeVisible();
  await page.screenshot({
    path: testInfo.outputPath("dashboard-mobile.png"),
    fullPage: true,
  });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  await page.route("**/backend/api/dashboard", (route) => route.abort());
  await page.reload();
  await expect(page.locator("p[role=alert]")).toContainText("无法连接服务");
  await page.unroute("**/backend/api/dashboard");
  await page.getByRole("button", { name: "重试", exact: true }).click();
  await expect(page.getByText("还没有进行中的项目")).toBeVisible();
  await page.getByRole("link", { name: "任务管理", exact: true }).click();
  await expect(page).toHaveURL(/\/tasks$/);
  await expect(page.getByRole("heading", {name:"任务管理",exact:true})).toBeVisible();
  await page.getByRole("button", { name: "新建任务", exact: true }).click();
  const modal = page.getByRole("dialog", { name: "新建任务" });
  await modal.getByLabel("任务标题").fill("手机端记录下一步");
  await modal.getByRole("button", { name: "创建任务", exact: true }).click();
  await expect(modal).not.toBeVisible();
  await expect(
    page.getByRole("link", { name: "手机端记录下一步", exact: true }),
  ).toBeVisible();
  await page.screenshot({
    path: testInfo.outputPath("tasks-mobile.png"),
    fullPage: true,
  });
});
