import { Page, expect, test } from "@playwright/test";

const EPISODIO = "Meu Podcast 97 - Tela do corte (teste)";
const CORTE = `/episodios/${encodeURIComponent(EPISODIO)}/cortes/1`;

// A tela do corte como ela vem: sem a edição avançada.
test.use({ storageState: { cookies: [], origins: [] } });

const abrir = (page: Page, titulo: string) => page.locator("details.ajuste > summary", { hasText: titulo }).click();
const refeito = (page: Page) => expect(page.getByText("Corte refeito. Assista de novo.")).toBeVisible({ timeout: 25_000 });

test.describe("mudar o corte tocando", () => {
  test.describe.configure({ mode: "serial" }); // cada teste monta o corte de novo, no mesmo episódio

  // Vem primeiro: a montagem de mentira dos outros testes deixa o corte.mp4 vazio.
  test("mostra o que a esteira decidiu, escolhe a capa e baixa o pacote", async ({ page }) => {
    await page.goto(CORTE);
    await expect(page.getByText("Ouvi “Farina”, corrigi para “farinha”.")).toBeVisible();
    await abrir(page, "Fotos e imagens");
    await expect(page.getByText("só havia logotipos")).toBeVisible();

    await page.getByRole("button", { name: "Separar três quadros" }).click();
    const segundo = page.getByRole("radio", { name: /^Quadro 2/ });
    await expect(segundo).toBeAttached({ timeout: 25_000 });
    await page.locator(".quadro-opcao", { has: segundo }).click();
    await expect(page.getByText("Vai na publicação e no pacote para postar à mão.")).toBeVisible();
    await page.reload();
    await expect(segundo).toBeChecked();

    const baixar = page.getByRole("link", { name: "Baixar tudo para postar à mão" });
    const [pacote] = await Promise.all([page.waitForEvent("download"), baixar.click()]);
    expect(pacote.suggestedFilename()).toBe("01 O preço do pão.zip");
  });

  test("tira só o “né” tocando nele, e traz de volta", async ({ page }) => {
    await page.goto(CORTE);
    await abrir(page, "O que é dito");
    await page.getByText("né,", { exact: true }).click();
    await expect(page.getByText(/A fala vai ficar assim/)).toContainText("O pão, subiu de preço.");
    await page.getByRole("button", { name: "Tirar “né”" }).click();
    await refeito(page);
    await expect(page.locator("del")).toHaveText("né,");
    await page.getByRole("button", { name: /O pão,/ }).click();
    await page.getByRole("button", { name: "Trazer “né” de volta" }).click();
    await refeito(page);
    await expect(page.locator("del")).toHaveCount(0);
  });

  test("arrasta o enquadramento e monta com ele", async ({ page }) => {
    await page.goto(CORTE);
    await abrir(page, "Enquadramento");
    const lados = page.getByRole("slider", { name: "Para os lados" });
    const antes = await lados.inputValue();
    const janela = page.locator(".janela");
    await janela.scrollIntoViewIfNeeded();
    const caixa = (await janela.boundingBox())!;
    await page.mouse.move(caixa.x + caixa.width / 2, caixa.y + caixa.height / 2);
    await page.mouse.down();
    await page.mouse.move(caixa.x + caixa.width / 2 + 60, caixa.y + caixa.height / 2, { steps: 5 });
    await page.mouse.up();
    const depois = await lados.inputValue();
    expect(Number(depois)).toBeGreaterThan(Number(antes));
    await page.getByRole("button", { name: "Montar com 1 cena mudada" }).click();
    await refeito(page);
    await expect(page.getByRole("slider", { name: "Para os lados" })).toHaveValue(depois); // a cena lida de novo é a que ficou
  });

  test("escolhe a aparência pela amostra", async ({ page }) => {
    await page.goto(CORTE);
    await abrir(page, "Aparência");
    await page.locator(".quadro-opcao", { hasText: "Impacto" }).click({ timeout: 20_000 });
    await page.getByRole("button", { name: "Montar com esta aparência" }).click();
    await refeito(page);
  });
});

// O que vem da pessoa (título, fala, texto do post) está em português no episódio de teste; o resto da tela, não pode.
const DO_CANAL = "video, .cal-num, .cal-linha li, .cal-dia li, .prog-corpo, .ver-texto, .frase, q, .ver-porque, .fita, .alternar-idioma, a[href^='/episodios'], textarea, option";
const PORTUGUES = /[ãõç]|\b(?:corte|cortes|montar|montando|carregando|salvar|voltar|sem|baixar|abrir|escolha|tirar|você|não|foto|fotos|imagem|imagens|nenhum|nenhuma|legenda|vídeo)\b/i;

for (const [nome, rota] of [
  ["início", "/"],
  ["episódio", `/episodios/${encodeURIComponent(EPISODIO)}`],
  ["calendário", `/episodios/${encodeURIComponent(EPISODIO)}?aba=calendario`],
  ["imagens", `/episodios/${encodeURIComponent(EPISODIO)}?aba=imagens`],
  ["descartados", `/episodios/${encodeURIComponent(EPISODIO)}?aba=descartados`],
  ["corte", CORTE],
  ["programar", `/episodios/${encodeURIComponent("Meu Podcast 98 - Programar (teste)")}/programar`],
  ["configurações", "/configuracoes"],
]) {
  test(`em inglês e no celular: ${nome}`, async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem("clipline.idioma", "en"));
    await page.setViewportSize({ width: 360, height: 740 });
    await page.goto(rota);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    for (const parte of await page.locator("details.ajuste > summary").all()) await parte.click();
    await expect(page.locator(".esqueleto")).toHaveCount(0, { timeout: 25_000 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
    const linhas = await page.evaluate((doCanal) => {
      const copia = document.body.cloneNode(true) as HTMLElement;
      copia.querySelectorAll(`${doCanal}, script, style`).forEach((e) => e.remove());
      const rotulos = [...copia.querySelectorAll("[aria-label], [title], [placeholder], [alt]")].flatMap((e) =>
        ["aria-label", "title", "placeholder", "alt"].map((a) => e.getAttribute(a) ?? ""));
      const textos: string[] = [];
      const passeio = document.createTreeWalker(copia, NodeFilter.SHOW_TEXT);
      while (passeio.nextNode()) textos.push(passeio.currentNode.textContent!.trim());
      return [...textos, ...rotulos].filter(Boolean);
    }, DO_CANAL);
    expect(linhas.filter((l) => ![EPISODIO, "O preço do pão"].includes(l) && PORTUGUES.test(l))).toEqual([]);
  });
}
