import { test, expect } from "@playwright/test";
import { randomUUID } from "node:crypto";

test("保存、提取、分别审核、刷新和追溯", async ({ page, baseURL }, info) => {
  test.skip(
    process.env.LOOPMATE_ISOLATED_INBOX_E2E !== "1",
    "需要显式指定隔离 API 与数据库",
  );
  expect(new URL(baseURL!).hostname).toBe("127.0.0.1");
  test.setTimeout(180000);
  await page.goto("/login");
  await page.getByRole("button", { name: "注册账号", exact: true }).click();
  await page.getByLabel("你的称呼").fill("收件箱验收");
  await page
    .getByLabel("邮箱", { exact: true })
    .fill("e2e-" + randomUUID() + "@loopmate.test");
  await page
    .getByLabel("密码", { exact: true })
    .fill("E2E-only-" + randomUUID());
  await page.getByRole("button", { name: "注册并进入工作空间" }).click();
  await page.getByRole("link", { name: "智能收件箱" }).click();
  const raw = "请整理一份产品访谈提纲。不得在提纲中包含客户姓名。";
  await page.getByLabel("工作原文").fill(raw);
  await page.getByRole("button", { name: "保存原文" }).click();
  await expect(page.getByText(raw, { exact: true })).toBeVisible();
  const response = page.waitForResponse(
    (r) => r.request().method() === "POST" && r.url().endsWith("/extractions"),
    { timeout: 95000 },
  );
  await page.getByRole("button", { name: "提取建议" }).click();
  const extraction = await response;
  expect(extraction.status(), await extraction.text()).toBe(200);
  const run = await extraction.json();
  expect(run.status).toBe("completed");
  await expect(page.getByTestId("item-task")).toHaveCount(1);
  expect(
    (await (await page.request.get("/backend/api/tasks")).json()).total,
  ).toBe(0);
  const shot = async (name: string) => {
    await page.screenshot({
      path: info.outputPath(name + ".png"),
      fullPage: true,
    });
  };
  await shot("01-extracted");
  const linkCount = await page.getByTestId("review-link").count();
  expect(linkCount).toBeGreaterThan(0);
  const act = async (label: string) => {
    const changed = page.waitForResponse(
      (r) => r.request().method() === "POST" && r.url().endsWith("/review"),
    );
    const refreshed = page.waitForResponse(
      (r) =>
        r.request().method() === "GET" && r.url().endsWith("/" + run.batch_id),
    );
    await page
      .getByRole("button", { name: label, exact: true })
      .first()
      .click();
    const r = await changed;
    expect(r.status(), await r.text()).toBe(200);
    await refreshed;
  };
  const facts = page.getByRole("button", { name: "接受事实", exact: true });
  for (let n = await facts.count(); n > 0; n--) {
    await act("接受事实");
    await expect(facts).toHaveCount(n - 1);
  }
  await page.reload();
  await expect(page.getByRole("button", { name: "接受关联" })).toHaveCount(
    linkCount,
  );
  for (let n = linkCount; n > 0; n--) {
    await act("接受关联");
    await expect(page.getByRole("button", { name: "接受关联" })).toHaveCount(
      n - 1,
    );
  }
  const card = page.getByTestId("item-task");
  await card.getByRole("button", { name: "修改文本" }).click();
  await card.getByLabel("审核文本").fill("准备产品访谈提纲");
  await card.getByRole("button", { name: "保存修改" }).click();
  await expect(
    card.getByRole("heading", { name: "准备产品访谈提纲" }),
  ).toBeVisible();
  await act("确认并创建任务");
  await page.reload();
  await expect(page.getByRole("link", { name: "查看任务" })).toBeVisible();
  await shot("02-reviewed");
  await page.getByRole("link", { name: "查看任务" }).click();
  await expect(
    page.getByRole("heading", { name: "准备产品访谈提纲" }),
  ).toBeVisible();
  await shot("03-task-source");
  await page.getByRole("link", { name: "查看收件箱原文" }).click();
  await expect(page).toHaveURL(new RegExp("batch=" + run.batch_id));
  await expect(page.getByRole("link", { name: "查看任务" })).toBeVisible();
  await page.getByText(/审核记录（/).click();
  await expect(page.getByText(/修改文本 · /)).toBeVisible();
});

test("确定性日期窗口需要人工澄清，普通精度可主动暂缓", async ({
  page,
  baseURL,
}, info) => {
  test.skip(
    process.env.LOOPMATE_INBOX_TEST_DOUBLE !== "1" ||
      process.env.LOOPMATE_ISOLATED_INBOX_E2E !== "1",
    "需要隔离模型替身",
  );
  expect(new URL(baseURL!).hostname).toBe("127.0.0.1");
  test.setTimeout(150000);
  await page.goto("/login");
  await page.getByRole("button", { name: "注册账号", exact: true }).click();
  await page.getByLabel("你的称呼").fill("日期审核");
  await page
    .getByLabel("邮箱", { exact: true })
    .fill("e2e-" + randomUUID() + "@loopmate.test");
  await page
    .getByLabel("密码", { exact: true })
    .fill("E2E-only-" + randomUUID());
  await page.getByRole("button", { name: "注册并进入工作空间" }).click();
  await page.getByRole("link", { name: "智能收件箱" }).click();
  const open = async (raw: string) => {
    await page.getByLabel("工作原文").fill(raw);
    await page.getByRole("button", { name: "保存原文" }).click();
    await page.getByRole("button", { name: "提取建议" }).click();
    await expect(page.getByTestId("item-date").first()).toBeVisible();
  };
  const all = async (label: string) => {
    const buttons = page.getByRole("button", { name: label, exact: true });
    for (let n = await buttons.count(); n > 0; n--) {
      await buttons.first().click();
      await expect(buttons).toHaveCount(n - 1);
    }
  };
  await open(
    "报告须在本周五 17 点前提交，同一报告只能本周六 9 点后提交。另请整理通讯录。",
  );
  await all("接受事实");
  await all("接受关联");
  const report = page
    .getByTestId("item-task")
    .filter({ has: page.getByRole("heading", { name: "提交报告" }) });
  await expect(report.getByRole("alert")).toContainText("强制时间冲突");
  await expect(
    report.getByRole("button", { name: "确认并创建任务" }),
  ).toBeDisabled();
  await page
    .getByTestId("item-task")
    .filter({ has: page.getByRole("heading", { name: "整理通讯录" }) })
    .getByRole("button", { name: "确认并创建任务" })
    .click();
  await expect(page.getByRole("link", { name: "查看任务" })).toBeVisible();
  await page.reload();
  await expect(report.getByRole("alert")).toContainText("强制时间冲突");
  await page.screenshot({
    path: info.outputPath("04-conflict.png"),
    fullPage: true,
  });
  await page.getByRole("link", { name: "返回收件箱" }).click();
  await open("请于本周五交付采购清单，当天几点都可以。");
  await all("接受事实");
  await all("接受关联");
  await page.getByText("确认截止时间或暂缓具体时刻", { exact: true }).click();
  await page.getByLabel("暂缓原因").fill("已确认交付日，具体时刻待负责人补充");
  await page.getByRole("button", { name: "暂缓具体时刻", exact: true }).click();
  await expect(page.getByText(/日期已归属，时刻待补充/)).toBeVisible();
  await page.getByRole("button", { name: "确认并创建任务" }).click();
  await page.getByRole("link", { name: "查看任务" }).click();
  await expect(
    page.getByText("日期归属已确认，具体时刻待补充。"),
  ).toBeVisible();
  await page.getByRole("link", { name: "智能收件箱" }).click();
  await open("请准备简报。原话只有“周五之前”，不清楚指哪一项。");
  await all("接受事实");
  await all("接受关联");
  await page.getByLabel("此关联的澄清答复").fill("负责人确认，该日期属于简报。");
  await page.getByRole("button", { name: "保存澄清答复" }).click();
  await expect(page.getByText("人工澄清 · 负责人确认，该日期属于简报。")).toBeVisible();
  await page.reload();
  await expect(page.getByText("人工澄清 · 负责人确认，该日期属于简报。")).toBeVisible();
  await expect(page.getByRole("button", { name: "确认并创建任务" })).toBeDisabled();
  if (process.env.LOOPMATE_DEMO_FIXTURES === "1") {
    await page.getByRole("link", { name: "返回收件箱" }).click();
    await page.getByLabel("工作原文").fill("我们团队有 5 人，最近收集了反馈，还没有确定具体交付事项。");
    await page.getByRole("button", { name: "保存原文" }).click();
    const extraction = "**/extractions";
    const sent = page.waitForRequest((r) => r.method() === "POST" && r.url().endsWith("/extractions"));
    let release!: () => void;
    const wait = new Promise<void>((resolve) => { release = resolve; });
    await page.route(extraction, async (route) => {
      await wait;
      await route.continue();
    });
    await page.getByRole("button", { name: "提取建议" }).click();
    try {
      await sent;
      await expect(page.getByRole("button", { name: "正在提取…" })).toBeDisabled();
    } finally {
      release();
    }
    await expect(page.getByText("原文没有明确指派任务。")).toBeVisible();
    await page.unroute(extraction);
    await page.getByRole("link", { name: "返回收件箱" }).click();
    const unsupported = "离线演示中的未配置样本";
    await page.getByLabel("工作原文").fill(unsupported);
    await page.getByRole("button", { name: "保存原文" }).click();
    await page.getByRole("button", { name: "提取建议" }).click();
    await expect(page.getByRole("alert").filter({ hasText: "离线演示未配置此样本" }).first()).toBeVisible();
    await page.reload();
    await expect(page.getByText(unsupported, { exact: true })).toBeVisible();
    await expect(page.getByRole("alert").filter({ hasText: "离线演示未配置此样本" })).toBeVisible();
  }
});
