import { expect, test } from "@playwright/test";

const EPISODIO = "Meu Podcast 99 - Convidado (teste)";

// O painel como ele vem: sem a edição avançada.
test.use({ storageState: { cookies: [], origins: [] } });

test("cola o link, confirma que pode usar e acompanha até o fim", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Link do vídeo").fill("https://youtu.be/abcdefghijk");
  await page.getByRole("button", { name: "Fazer os cortes" }).click();

  const pergunta = page.getByRole("group", { name: /Conversa de teste/ });
  await expect(pergunta).toContainText("Este vídeo é do canal Canal de Teste.");
  await expect(pergunta).toBeFocused();
  await pergunta.getByRole("button", { name: "Sim, fazer os cortes" }).click();

  const fazendo = page.getByRole("region", { name: "Fazendo agora" });
  await expect(fazendo.getByRole("heading", { name: "Conversa de teste" })).toBeVisible();
  await expect(fazendo).toHaveCount(0, { timeout: 20_000 }); // terminou: sai da lista sozinho
});

test("do episódio ao corte: refaz com um clique e volta com o vídeo", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("img", { name: /3 cortes em 0:30 de conversa/ })).toBeVisible();
  await page.getByRole("link", { name: /1\. Um/ }).click();

  await expect(page.getByRole("heading", { level: 1, name: "Um" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Aprovar" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Trecho" })).toHaveCount(0);

  await page.getByRole("button", { name: "Refazer" }).click();
  await expect(page.getByLabel("O que mudar neste corte?")).toBeFocused();
  await page.getByRole("button", { name: "Tirar as imagens" }).click();
  await expect(page.getByText("Corte refeito. Assista de novo.")).toBeVisible({ timeout: 15_000 });

  await page.getByRole("button", { name: "Edição avançada" }).click();
  await expect(page.getByRole("heading", { name: "Informações" })).toBeVisible();
  await page.getByRole("button", { name: "Voltar à tela simples" }).click();
  await expect(page.getByRole("button", { name: "Refazer" })).toBeVisible();
});

test("no celular nada passa da largura da tela", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  for (const caminho of ["/", `/episodios/${encodeURIComponent(EPISODIO)}/cortes/1`]) {
    await page.goto(caminho);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    const sobra = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(sobra, caminho).toBeLessThanOrEqual(0);
  }
  await expect(page.getByRole("button", { name: "Aprovar" })).toBeInViewport();
});
