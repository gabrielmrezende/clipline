import { expect, test } from "@playwright/test";

// As contas e as redes são de mentira (esteira/painel/falso.py): nada sai deste computador.
const EPISODIO = "Meu Podcast 98 - Programar (teste)";
const TELA = `/episodios/${encodeURIComponent(EPISODIO)}`;

test.use({ storageState: { cookies: [], origins: [] } });

test("aprova os cortes, programa todos de uma vez e cancela um", async ({ page }) => {
  await page.goto(`${TELA}/cortes/1`);
  await page.getByRole("button", { name: "Aprovar" }).click();
  await page.getByRole("link", { name: "Ver o próximo Segundo pronto" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Segundo pronto" })).toBeVisible();
  await page.getByRole("button", { name: "Aprovar" }).click();
  await expect(page.getByRole("link", { name: "Programar os 2 aprovados" })).toBeVisible();

  await page.goto("/");
  await page.getByRole("link", { name: "Programar os 2 aprovados" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Programar os cortes" })).toBeVisible();
  const segundo = page.getByLabel("Dia e hora de Segundo pronto");
  const antes = await segundo.inputValue();
  await page.getByLabel("Horário", { exact: true }).fill("12:30");
  await page.getByLabel("Espaço").selectOption("7");
  await expect(segundo).toHaveValue(/T12:30$/);
  expect((await segundo.inputValue()) > antes).toBe(true); // uma semana depois do primeiro, e não no dia seguinte

  await page.getByRole("button", { name: "Ver o resumo" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Confira antes de programar" })).toBeFocused();
  await page.getByText("Textos: YouTube, TikTok").first().click();
  await expect(page.getByText("Título: A Fórmula 1 faz sportswashing?").first()).toBeVisible();

  await page.getByRole("button", { name: "Programar 2 cortes" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "2 cortes programados" })).toBeVisible({ timeout: 20_000 });
  const primeiro = page.getByRole("listitem").filter({ has: page.getByRole("heading", { name: "1. Primeiro pronto" }) });
  await expect(primeiro).toContainText("YouTube: enviado, privado");
  await expect(primeiro).toContainText("TikTok: espera o horário");
  await page.getByRole("button", { name: "Cancelar Primeiro pronto" }).click();
  await expect(page.getByText("Cancelado em TikTok: Primeiro pronto.")).toBeVisible();
  await expect(primeiro).not.toContainText("TikTok");

  await page.goto("/");
  await expect(page.getByRole("link", { name: "Ver os 2 programados" })).toBeVisible();
});

test("a tela de programar cabe no celular", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto(`${TELA}/programar`);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
});
