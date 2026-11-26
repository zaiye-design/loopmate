import { expect, test } from "@playwright/test";
import { randomUUID } from "node:crypto";

test("反馈证据、能力画像、岗位对比及后续交付", async ({
  page,
  baseURL,
}, info) => {
  test.skip(
    process.env.LOOPMATE_GROWTH_E2E !== "1",
    "仅在独立成长验收环境运行",
  );
  expect(new URL(baseURL!).hostname).toBe("127.0.0.1");
  test.setTimeout(210000);
  const headers = { Origin: baseURL!, "X-LoopMate-Request": "1" };
  await page.goto("/login");
  await page.getByRole("button", { name: "注册账号", exact: true }).click();
  await page.getByLabel("你的称呼").fill("林禾 · 演示");
  await page
    .getByLabel("邮箱", { exact: true })
    .fill("growth-" + randomUUID() + "@loopmate.test");
  await page.getByLabel("密码", { exact: true }).fill("Growth-" + randomUUID());
  await page.getByRole("button", { name: "注册并进入工作空间" }).click();
  await page.getByRole("link", { name: "成长智能", exact: true }).click();
  const seed = async (route: string, data: object) => {
    const r = await page.request.post("/backend/api/" + route, {
      headers,
      data,
    });
    expect(r.ok(), await r.text()).toBe(true);
    return r.json();
  };
  const project = await seed("projects", { name: "访谈研究试点" });
  const task = await seed("tasks", {
    title: "归纳访谈主题",
    project_id: project.id,
  });
  const achievement = await seed("achievements", {
    title: "访谈主题图谱",
    status: "confirmed",
    result: "完成了首轮主题归类。",
    task_ids: [task.id],
    project_id: project.id,
  });
  const attachment = await page.request.post(
    "/backend/api/achievements/" +
      achievement.id +
      "/attachments?filename=themes.png",
    {
      headers: { ...headers, "Content-Type": "image/png" },
      data: Buffer.from(
        "iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAEklEQVR4nGNsWDGVgYGBiQEMABTxAcHLlMrYAAAAAElFTkSuQmCC",
        "base64",
      ),
    },
  );
  expect(attachment.ok(), await attachment.text()).toBe(true);
  await page.reload();
  const raw =
    "这次复盘中，你能把访谈记录归纳为清晰的主题，并用原话说明每个主题。下次请为每个假设写出验证步骤。";
  await page.getByLabel("反馈标题").fill("访谈试点 · 导师评价");
  await page.getByLabel("反馈原文").fill(raw);
  await page.getByLabel("关联任务").selectOption(task.id);
  await page.getByRole("button", { name: "保存原文" }).click();
  const started = Date.now();
  const analyzed = page.waitForResponse(
    (r) => r.request().method() === "POST" && r.url().endsWith("/analyze"),
    { timeout: 80000 },
  );
  await page.getByRole("button", { name: "分析反馈" }).click();
  const feedbackResponse = await analyzed;
  expect(feedbackResponse.ok(), await feedbackResponse.text()).toBe(true);
  const feedback = await feedbackResponse.json();
  const feedbackMs = Date.now() - started;
  expect(feedback.findings.length).toBeGreaterThan(0);
  for (const f of feedback.findings) expect(raw).toContain(f.proposal.quote);
  const strong = feedback.findings.find(
    (f: { proposal: { kind: string } }) => f.proposal.kind === "strength",
  );
  expect(strong).toBeTruthy();
  expect(
    await (await page.request.get("/backend/api/growth/skills")).json(),
  ).toHaveLength(0);
  const card = page.getByTestId("finding-" + strong.id);
  await card.getByText("修改结论与能力归属").click();
  await card.getByLabel("能力名称").fill("访谈分析");
  await card.getByRole("button", { name: "确认加入画像" }).click();
  await expect(card.getByRole("link", { name: "查看对应能力" })).toBeVisible();
  await page.screenshot({
    path: info.outputPath("feedback.png"),
    fullPage: true,
  });
  await page.getByRole("link", { name: "查看对应能力" }).first().click();
  await page.getByLabel("添加成果证据").selectOption(achievement.id);
  await page.getByRole("button", { name: "关联成果", exact: true }).click();
  await expect(page.getByRole("link", { name: "themes.png" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("link", { name: "访谈主题图谱" })).toBeVisible();
  await page.screenshot({
    path: info.outputPath("profile.png"),
    fullPage: true,
  });
  await page.getByRole("link", { name: "岗位能力对比", exact: true }).click();
  const source =
    "负责访谈分析，能从原始记录提炼主题。能够设计可复用的 SQL 查询。";
  await page.getByLabel("岗位名称").fill("产品研究专员");
  await page.getByLabel("招聘 JD 原文").fill(source);
  const run = page.waitForResponse(
    (r) =>
      r.request().method() === "POST" && r.url().endsWith("/growth/reports"),
    { timeout: 80000 },
  );
  const reportStart = Date.now();
  await page.getByRole("button", { name: "分析岗位要求", exact: true }).click();
  const response = await run;
  expect(response.ok(), await response.text()).toBe(true);
  const report = await response.json();
  const reportMs = Date.now() - reportStart;
  expect(
    report.results.some((r: { status: string }) => r.status === "supported"),
  ).toBe(true);
  expect(
    report.results.some((r: { status: string }) => r.status === "uncovered"),
  ).toBe(true);
  for (const r of report.results) expect(source).toContain(r.requirement);
  const thematic = report.results.filter((r: {requirement: string}) => r.requirement.includes("主题"));
  expect(thematic.length).toBeGreaterThan(0);
  for (const row of thematic) {
    expect(row.status).toBe("supported");
    expect(row.profile.feedback.some((f: {quote:string}) => raw.includes(f.quote))).toBe(true);
  }
  await expect(page).toHaveURL(new RegExp("id=" + report.id));
  await page.reload();
  const missing = page
    .getByTestId("requirement-uncovered")
    .filter({ hasText: "SQL" })
    .first();
  await expect(missing).toBeVisible();
  await expect(missing.getByText("请先完成能力匹配与建议审核，保存后即可创建成长任务。")).toBeVisible();
  await expect(missing.getByText("转为正式任务", { exact: true })).toHaveCount(0);
  await page.screenshot({ path: info.outputPath("gap.png"), fullPage: true });
  await missing.getByText("审核能力匹配与建议", { exact: true }).click();
  await missing.getByLabel("改进建议").fill("编写三条 SQL 并验证结果");
  await missing.getByRole("button", { name: "保存审核结果" }).click();
  await expect(missing.getByText("转为正式任务", { exact: true })).toBeVisible();
  await page.reload();
  await missing.getByText("转为正式任务", { exact: true }).click();
  await expect(missing.getByLabel("成长任务标题")).toHaveValue("编写三条 SQL 并验证结果");
  await missing.getByRole("button", { name: "确认创建任务" }).click();
  const formal = page
    .getByRole("link", { name: "查看已创建的成长任务" })
    .first();
  await expect(formal).toBeVisible();
  const tid = (await formal.getAttribute("href"))!.split("/").pop();
  await formal.click();
  await expect(
    page.getByRole("heading", { name: "编写三条 SQL 并验证结果" }),
  ).toBeVisible();
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "删除任务" }).click();
  await expect(page.getByRole("main").getByRole("alert")).toHaveText(
    "该任务已关联成长报告，不能删除。可以将任务状态改为已取消，以保留历史记录。",
  );
  await expect(page).toHaveURL(new URL("/tasks/" + tid, baseURL!).href);
  await page.getByRole("link", { name: "返回任务列表" }).click();
  await expect(page.getByRole("link", { name: "编写三条 SQL 并验证结果" })).toHaveAttribute("href", "/tasks/" + tid);
  await seed("achievements", {
    title: "查询验证笔记",
    status: "confirmed",
    task_ids: [tid],
    tags: ["SQL 查询"],
  });
  const skills = await (
    await page.request.get("/backend/api/growth/skills")
  ).json();
  expect(
    skills.find((s: { name: string }) => s.name === "SQL 查询").achievements[0]
      .tasks[0].id,
  ).toBe(tid);
  await info.attach("observations", {
    body: JSON.stringify(
      {
        raw,
        feedbackMs,
        findings: feedback.findings.map(
          (f: { proposal: object }) => f.proposal,
        ),
        source,
        reportMs,
        requirements: report.results.map(
          (r: {
            requirement: string;
            matched_skill: string | null;
            status: string;
            action: string;
            evidence_keys: string[];
          }) => ({
            quote: r.requirement,
            match: r.matched_skill,
            status: r.status,
            action: r.action,
            evidence: r.evidence_keys,
          }),
        ),
      },
      null,
      2,
    ),
    contentType: "application/json",
  });
});
