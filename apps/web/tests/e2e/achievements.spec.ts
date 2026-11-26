import { test, expect } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { spawnSync } from "node:child_process";
import path from "node:path";
import { readFile, writeFile } from "node:fs/promises";
const emails: string[] = [];
test.afterAll(() => {
  if (emails.length) {
    const r = spawnSync(
      "D:/Program/Miniconda/envs/loopmate/python.exe",
      [path.resolve("../../services/api/tests/cleanup_e2e.py")],
      { input: JSON.stringify(emails), encoding: "utf8" },
    );
    if (r.status !== 0) throw new Error(r.stderr);
  }
});
test("成果 STAR、多任务关联、四类证据上传下载、刷新持久化与状态流转", async ({
  page, playwright, baseURL,
}, info) => {
  test.setTimeout(150000);
  const requests: { method: string; path: string; status: number }[] = [];
  page.on("response", (r) => {
    const url = new URL(r.url());
    if (url.pathname.startsWith("/backend/api/achievements") || url.pathname === "/backend/api/dashboard")
      requests.push({ method: r.request().method(), path: url.pathname + url.search, status: r.status() });
  });
  const email = "e2e-" + randomUUID() + "@loopmate.test";
  emails.push(email);
  await page.goto("/login");
  await page.getByRole("button", { name: "注册账号", exact: true }).click();
  await page.getByLabel("你的称呼").fill("林小满（自动化测试）");
  await page.getByLabel("邮箱", { exact: true }).fill(email);
  await page.getByLabel("密码", { exact: true }).fill(randomUUID());
  await page.getByRole("button", { name: "注册并进入工作空间" }).click();
  await expect(
    page.getByRole("heading", { name: "你好，林小满（自动化测试）。" }),
  ).toBeVisible();
  await page.goto("/achievements");
  await expect(page.getByText("从第一份真实成果开始", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "新建成果", exact: true }).click();
  await expect(page.getByRole("dialog", { name: "新建成果" })).toBeVisible();
  await page.getByRole("button", { name: "取消", exact: true }).click();
  const headers = {
    Origin: new URL("/", baseURL).origin,
    "X-LoopMate-Request": "1",
  };
  const pr = await page.request.post("/backend/api/projects", {
    headers,
    data: { name: "用户研究项目", status: "active" },
  });
  expect(pr.status()).toBe(201);
  const project = await pr.json();
  const tasks = [];
  for (const title of ["完成用户访谈", "交付研究报告"]) {
    const r = await page.request.post("/backend/api/tasks", {
      headers,
      data: { title, project_id: project.id, status: "done" },
    });
    expect(r.status()).toBe(201);
    tasks.push(await r.json());
  }
  await page.goto("/tasks/" + tasks[0].id);
  await page.getByRole("link", { name: "创建成果", exact: true }).click();
  let modal = page.getByRole("dialog", { name: "新建成果" });
  await modal.getByLabel("成果名称").fill("完成新用户体验研究");
  await modal
    .getByLabel("成果描述")
    .fill("整理访谈发现与改进建议，交付可追溯的研究报告。");
  await modal.getByLabel("能力标签").fill("用户研究，沟通协作");
  await modal.getByLabel("完成时间").fill("2026-11-15T15:30");
  await expect(modal.getByLabel("所属项目")).toHaveValue(project.id);
  await expect(modal.getByLabel("完成用户访谈 · 已完成")).toBeChecked();
  await modal.getByLabel("交付研究报告 · 已完成").check();
  await modal.getByText("补充工作背景与真实贡献（STAR）", { exact: true }).click();
  const star = {
    工作背景: "新用户入门路径存在理解障碍，需要访谈验证。",
    我的职责: "负责访谈设计、执行和研究报告交付。",
    实际行动: "汇总访谈记录，归纳问题并提出三项改进建议。",
    可验证结果: "交付研究报告及访谈证据，完成团队评审。",
    影响描述: "为后续入门流程设计提供可追溯依据。",
  };
  for (const [label, value] of Object.entries(star)) await modal.getByLabel(label).fill(value);
  await page.screenshot({ path: info.outputPath("achievement-star-form.png"), fullPage: true });
  await modal.getByRole("button", { name: "创建成果", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "完成新用户体验研究" }),
  ).toBeVisible();
  const aid = page.url().split("/").at(-1)!;
  expect(
    (await page.request.get("/backend/api/achievements/" + aid)).status(),
  ).toBe(200);
  await expect(
    page.getByRole("link").filter({ hasText: "交付研究报告" }),
  ).toBeVisible();
  await expect(page.getByRole("link", { name: "用户研究项目 ↗" })).toBeVisible();
  const files = ["evidence.png", "evidence.pdf", "evidence.docx", "evidence.xlsx"];
  for (const file of files) {
    const fixture = path.resolve("tests/fixtures/" + file);
    await page.getByLabel("上传证据附件").setInputFiles(fixture);
    const row = page.locator(".evidence-row").filter({ hasText: file });
    await expect(row).toBeVisible();
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      row.getByRole("link", { name: "下载", exact: true }).click(),
    ]);
    expect(download.suggestedFilename()).toBe(file);
    expect(await readFile((await download.path())!)).toEqual(await readFile(fixture));
  }
  await page.reload();
  for (const text of Object.values(star)) await expect(page.getByText(text, { exact: true })).toBeVisible();
  for (const file of files) await expect(page.locator(".evidence-row").filter({ hasText: file })).toBeVisible();
  const persisted = await (await page.request.get("/backend/api/achievements/" + aid)).json();
  expect(persisted.project_id).toBe(project.id);
  expect(persisted.task_ids.sort()).toEqual(tasks.map(t => t.id).sort());
  expect(persisted.attachments).toHaveLength(4);
  await page.getByRole("button", { name: "编辑成果", exact: true }).click();
  modal = page.getByRole("dialog", { name: "编辑成果" });
  await modal.getByLabel("成果名称").fill("新用户体验研究与建议");
  await modal.getByRole("button", { name: "保存成果" }).click();
  await expect(page.getByRole("heading", { name: "新用户体验研究与建议" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "新用户体验研究与建议" })).toBeVisible();
  const url = "/backend/api/achievements/" + aid;
  const other = await playwright.request.newContext({
    baseURL, storageState: await page.context().storageState(), extraHTTPHeaders: headers,
  });
  try {
    const results = await Promise.all([
      other.patch(url, { data: { description: "另一客户端补充的说明" } }),
      page.request.patch(url, { headers, data: { impact_summary: "并发补充的影响" } }),
    ]);
    expect(results.map(r => r.status())).toEqual([200, 200]);
  } finally {
    await other.dispose();
  }
  const statusPayloads: unknown[] = [];
  page.on("request", request => {
    if (request.method() === "PATCH" && new URL(request.url()).pathname === url)
      statusPayloads.push(request.postDataJSON());
  });
  page.once("dialog", (d) => d.accept());
  await page.getByRole("button", { name: "确认成果", exact: true }).click();
  await expect(page.locator(".badge.confirmed")).toBeVisible();
  const confirmed = await (await page.request.get(url)).json();
  expect(confirmed.description).toBe("另一客户端补充的说明");
  expect(confirmed.impact_summary).toBe("并发补充的影响");
  expect(confirmed.confirmed_at).toBeTruthy();
  const lastConfirmation = page.locator(".detail-meta > div").filter({ hasText: "最近一次确认" });
  const confirmationText = await lastConfirmation.innerText();
  expect(confirmationText).not.toContain("暂无确认记录");
  await page.screenshot({
    path: info.outputPath("achievement-detail.png"),
    fullPage: true,
  });
  await page.goto("/achievements");
  await expect(page.getByRole("button", { name: "新建成果", exact: true })).toBeVisible();
  await expect(page.getByText("当前支持查看已记录成果；成果录入与证据管理将在下一阶段开放。")).toHaveCount(0);
  await page.getByLabel("搜索成果").fill("新用户");
  await page.getByLabel("成果状态").selectOption("confirmed");
  await page.getByLabel("能力标签").fill("用户研究");
  await expect(
    page.getByRole("heading", { name: "新用户体验研究与建议" }),
  ).toBeVisible();
  await page.screenshot({
    path: info.outputPath("achievement-list.png"),
    fullPage: true,
  });
  await page.getByLabel("搜索成果").fill("不存在的验收成果");
  await expect(page.locator(".achievement-card")).toHaveCount(0);
  await page.getByLabel("搜索成果").fill("新用户");
  await expect(page.locator(".achievement-card")).toHaveCount(1);
  await page.getByLabel("成果状态").selectOption("draft");
  await expect(page.locator(".achievement-card")).toHaveCount(0);
  await page.goto("/projects/" + project.id);
  await expect(page.getByRole("link").filter({ hasText: "新用户体验研究与建议" })).toBeVisible();
  await page.goto("/dashboard");
  await expect(page.getByRole("link").filter({ hasText: "新用户体验研究与建议" })).toBeVisible();
  await page.screenshot({ path: info.outputPath("achievement-dashboard.png"), fullPage: true });
  await page
    .getByRole("link")
    .filter({ hasText: "新用户体验研究与建议" })
    .click();
  await expect(page).toHaveURL(new RegExp("/achievements/" + aid + "$"));
  await page.getByRole("button", { name: "归档成果", exact: true }).click();
  await expect(page.locator(".badge.archived")).toBeVisible();
  await page.reload();
  await expect(page.locator(".badge.archived")).toBeVisible();
  await expect(lastConfirmation).toHaveText(confirmationText, { useInnerText: true });
  const dash = await (await page.request.get("/backend/api/dashboard")).json();
  expect(dash.achievements).toHaveLength(0);
  await page.goto("/dashboard");
  await expect(page.getByRole("heading", { name: "你好，林小满（自动化测试）。" })).toBeVisible();
  await expect(page.getByRole("link").filter({ hasText: "新用户体验研究与建议" })).toHaveCount(0);
  await page.goto("/achievements/" + aid);
  await page.getByRole("button", { name: "恢复为草稿", exact: true }).click();
  await expect(page.locator(".badge.draft")).toBeVisible();
  await page.reload();
  await expect(page.locator(".badge.draft")).toBeVisible();
  await expect(lastConfirmation).toHaveText(confirmationText, { useInnerText: true });
  const restored = await (await page.request.get(url)).json();
  expect(restored.confirmed_at).toBe(confirmed.confirmed_at);
  expect(restored.confirmed_by).toBe(confirmed.confirmed_by);
  expect(statusPayloads).toEqual([{ status: "confirmed" }, { status: "archived" }, { status: "draft" }]);
  for (const file of files) {
    page.once("dialog", (d) => d.accept());
    await page.locator(".evidence-row").filter({ hasText: file }).getByRole("button", { name: "删除附件" }).click();
    await expect(page.getByText(file, { exact: true })).toHaveCount(0);
  }
  page.once("dialog", (d) => d.accept());
  await page.getByRole("button", { name: "删除成果", exact: true }).click();
  await expect(page).toHaveURL(/\/achievements$/);
  expect(
    (await page.request.get("/backend/api/tasks/" + tasks[0].id)).status(),
  ).toBe(200);
  await writeFile(info.outputPath("browser-api-responses.json"), JSON.stringify(requests, null, 2));
  await info.attach("browser-api-responses", { path: info.outputPath("browser-api-responses.json"), contentType: "application/json" });
});
