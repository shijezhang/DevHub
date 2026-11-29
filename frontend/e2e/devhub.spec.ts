import { expect, test } from "@playwright/test";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const uniqueSuffix = () => `${Date.now()}-${Math.floor(Math.random() * 1000)}`;

test.afterEach(async ({ request }) => {
  // Never leave test-spawned processes behind, even when an assertion fails.
  const response = await request.get("/api/v1/services");
  if (!response.ok()) return;
  const services = (await response.json()) as Array<{
    id: string;
    runtime: { pid: number | null };
    management_mode: "MANAGED" | "ADOPTED";
  }>;
  for (const service of services) {
    if (!service.runtime.pid) continue;
    if (service.management_mode === "ADOPTED") {
      const stopped = await request.post(`/api/v1/services/${service.id}/stop`, {
        data: { confirm: true },
      });
      const body = stopped.ok() ? await stopped.json() : null;
      if (body?.still_running) {
        await request.post(`/api/v1/services/${service.id}/stop`, {
          data: { confirm: true, force: true },
        });
      }
    } else {
      await request.post(`/api/v1/services/${service.id}/stop`, { data: {} });
    }
  }
});

test("dashboard loads with live data and navigation works", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(String(error)));

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
  await expect(page.getByText("实时连接").first()).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText("Running Services")).toBeVisible();
  await expect(page.getByText("System Network")).toBeVisible();
  await expect(page.getByText(/最近扫描/).first()).toBeVisible();

  await page.getByRole("link", { name: "Services", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Services" })).toBeVisible();

  await page.getByRole("link", { name: "Discovery", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Discovery" })).toBeVisible();
  await expect(page.getByText("潜在开发服务")).toBeVisible();

  await page.getByRole("link", { name: "Settings", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Settings" })).toBeVisible();
  await expect(page.getByText("Development Directories")).toBeVisible();

  expect(errors).toEqual([]);
});

test("websocket reconnects when the socket is closed", async ({ page }) => {
  await page.addInitScript(() => {
    const NativeWebSocket = window.WebSocket;
    const sockets: WebSocket[] = [];
    (window as unknown as { __devhubSockets: WebSocket[] }).__devhubSockets = sockets;
    class TrackingWebSocket extends NativeWebSocket {
      constructor(url: string | URL, protocols?: string | string[]) {
        super(url, protocols);
        sockets.push(this);
      }
    }
    window.WebSocket = TrackingWebSocket as typeof WebSocket;
  });

  await page.goto("/");
  await expect(page.getByText("实时连接").first()).toBeVisible({ timeout: 15_000 });
  const initialSockets = await page.evaluate(
    () => (window as unknown as { __devhubSockets: WebSocket[] }).__devhubSockets.length,
  );
  expect(initialSockets).toBeGreaterThan(0);

  await page.evaluate(() => {
    (window as unknown as { __devhubSockets: WebSocket[] }).__devhubSockets[0].close();
  });

  await expect
    .poll(
      () =>
        page.evaluate(
          () =>
            (window as unknown as { __devhubSockets: WebSocket[] }).__devhubSockets
              .length,
        ),
      { timeout: 15_000 },
    )
    .toBeGreaterThan(initialSockets);
  await expect(page.getByText("实时连接").first()).toBeVisible({ timeout: 15_000 });
});

test("settings can be saved and survive reload", async ({ page }) => {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), "devhub-e2e-settings-"));
  try {
    await page.goto("/settings");
    await expect(page.getByRole("heading", { name: "Settings" })).toBeVisible();

    await page.getByPlaceholder("~/Projects 或 /Users/you/Code").fill(directory);
    await page.getByRole("button", { name: "添加目录" }).click();
    await expect(page.getByText(directory)).toBeVisible();
    await expect(page.getByText("未保存")).toBeVisible();

    await page.getByRole("button", { name: "保存设置" }).click();
    await expect(page.getByText("设置已保存", { exact: true })).toBeVisible();

    await page.reload();
    await expect(page.getByText(directory)).toBeVisible();
  } finally {
    fs.rmSync(directory, { recursive: true, force: true });
  }
});

test("discovery scan can be triggered from the UI", async ({ page }) => {
  await page.goto("/discovery");
  await expect(page.getByRole("heading", { name: "Discovery" })).toBeVisible();
  await page.getByRole("button", { name: "立即扫描" }).click();
  await expect(page.getByText("扫描完成", { exact: true })).toBeVisible();
});

test("managed service lifecycle through the UI", async ({ page }) => {
  const name = `E2E Echo ${uniqueSuffix()}`;
  const workdir = fs.mkdtempSync(path.join(os.tmpdir(), "devhub-e2e-service-"));
  fs.writeFileSync(
    path.join(workdir, "run.sh"),
    "#!/bin/bash\nwhile true; do echo tick-e2e; sleep 0.2; done\n",
    { mode: 0o755 },
  );

  try {
    await page.goto("/services");
    await expect(page.getByRole("heading", { name: "Services" })).toBeVisible();

    await page.getByRole("button", { name: "新建服务" }).first().click();
    await page.getByLabel("服务名称").fill(name);
    await page.getByLabel("工作目录").fill(workdir);
    await page.getByLabel("启动命令").fill("bash ./run.sh");
    await page.getByRole("button", { name: "创建服务" }).click();
    await expect(page.getByText("服务已创建", { exact: true })).toBeVisible();

    const drawer = page.getByRole("dialog");
    await expect(drawer).toBeVisible();
    await expect(drawer.getByText(name).first()).toBeVisible();
    await page.getByRole("button", { name: "关闭" }).click();

    await expect(page.getByRole("button", { name: "启动服务" })).toBeVisible();
    await page.getByRole("button", { name: "启动服务" }).click();
    await expect(page.getByText("服务已启动", { exact: true })).toBeVisible();
    const serviceRow = page.getByRole("row").filter({ hasText: name });
    await expect(serviceRow.getByText("运行中", { exact: true })).toBeVisible({
      timeout: 10_000,
    });

    await page.getByRole("button", { name: new RegExp(name) }).click();
    const detail = page.getByRole("dialog");
    await expect(detail.getByText(name).first()).toBeVisible();

    await detail.getByRole("tab", { name: "Processes" }).click();
    await expect(detail.getByRole("table")).toBeVisible({ timeout: 10_000 });
    await expect(detail.getByText(/个可确认进程/)).toBeVisible();

    await detail.getByRole("tab", { name: "Logs" }).click();
    await expect(detail.getByText(/tick-e2e/).first()).toBeVisible({ timeout: 10_000 });

    await detail.getByRole("button", { name: "停止服务" }).click();
    await expect(page.getByText("服务已停止", { exact: true })).toBeVisible();
    await expect(detail.getByText("已停止").first()).toBeVisible({ timeout: 10_000 });

    await detail.getByRole("button", { name: "删除" }).click();
    const deleteDialog = page.getByRole("dialog", { name: new RegExp(`删除“${name}`) });
    await expect(deleteDialog).toBeVisible();
    await deleteDialog.getByRole("button", { name: "确认删除" }).click();
    await expect(page.getByText("服务登记已删除", { exact: true })).toBeVisible();
    await expect(page.getByText(name)).toHaveCount(0);
  } finally {
    fs.rmSync(workdir, { recursive: true, force: true });
  }
});
