import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, vi } from "vitest";
import { gravarIdioma } from "../textos";
import { reiniciarTarefas } from "../useTarefas";
import { Programar, falhasDoLote, partesDoResumo } from "./Programar";

const BASE = "/api/episodios/Ep%201/programar";
const REDES = ["youtube", "instagram", "tiktok"];
const item = (numero: number, extra: object = {}) => ({
  numero, titulo: `Corte ${"ABCDEF"[numero - 1]}`, video: "1", data: `2026-11-0${numero + 1}T18:00`, do_calendario: false,
  redes: ["youtube", "tiktok"], livres: REDES, sem_conta: [], problemas: [], falhas: [], ...extra,
});
const programado = (numero: number, itens: object[]) => ({ numero, titulo: `Corte ${"ABCDEF"[numero - 1]}`, video: "1", itens });
const naFila = (rede: string, estado: string, extra: object = {}) => ({ rede, estado, link: "", erro: "", tentativas: 0, data: "2026-11-02T18:00", ...extra });
const proposta = (extra: object = {}) => ({
  fuso: "Brasília", fuso_id: "America/Sao_Paulo", hoje: "2026-11-01", inicio: "2026-11-02", hora: "18:00", intervalo: 1,
  contas: REDES, modos: { youtube: "privado", tiktok: "rascunho" }, itens: [item(1), item(2), item(3)], programados: [], ...extra,
});
const pedido = (extra: object = {}) => ({
  id: "t1", episodio: "Ep 1", numero: 1, arquivo: "", volume_db: 0, estado: "montando", mensagem: "", avisos: [], anterior: null,
  criado: 1, terminado: null, tipo: "programar", cortes: [1, 2, 3], progresso: "Programando 2 de 3: Corte B", ...extra,
});

let atual: object;
let tarefas: object[];
let tarefa: object;
let resumo: { status: number; corpo: object } | null;
let confirmacao: { status: number; corpo: object };
let lidas: string[];
let enviados: { url: string; corpo: Record<string, unknown> }[];
const json = (corpo: unknown, status = 200) => new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } });

beforeEach(() => {
  atual = proposta();
  tarefas = [];
  tarefa = pedido();
  resumo = null;
  confirmacao = { status: 202, corpo: pedido() };
  lidas = [];
  enviados = [];
  vi.stubGlobal("scrollTo", vi.fn());
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method === "POST") {
        const corpo = JSON.parse(String(init.body));
        enviados.push({ url, corpo });
        if (url === `${BASE}/resumo`) {
          if (resumo) return json(resumo.corpo, resumo.status);
          const itens = corpo.itens.map((i: { numero: number; data: string; redes: string[] }) => ({
            ...i, titulo: `Corte ${"ABCDEF"[i.numero - 1]}`,
            resumo: `Corte ${i.numero}: x\nVídeo: v.mp4\nData: dia ${i.data}\n\n== YouTube (privado)\nTítulo: T${i.numero}\n\nDescrição\n\n== TikTok (rascunho)\nLegenda`,
          }));
          return json({ marca: "m1", modos: { youtube: "privado", tiktok: "rascunho" }, itens });
        }
        if (url === BASE) return json(confirmacao.corpo, confirmacao.status);
        return json({ mensagens: [], itens: [] });
      }
      if (url.startsWith(BASE)) {
        lidas.push(url);
        return json(atual);
      }
      if (url === "/api/tarefas") return json(tarefas);
      if (url === "/api/tarefas/t1") return json(tarefa);
      return json({ detail: `sem resposta para ${url}` }, 404);
    }),
  );
});
afterEach(() => {
  reiniciarTarefas();
  vi.unstubAllGlobals();
  vi.useRealTimers();
  gravarIdioma("pt");
});

function abrir() {
  render(
    <MemoryRouter initialEntries={["/episodios/Ep%201/programar"]}>
      <Routes>
        <Route path="/episodios/:ep/programar" element={<Programar />} />
      </Routes>
    </MemoryRouter>,
  );
}
const linha = async (nome: string) => (await screen.findByRole("heading", { level: 2, name: nome })).closest("li")!;
const dia = (nome: string) => screen.getByLabelText(`Dia e hora de ${nome}`) as HTMLInputElement;

describe("Programar", () => {
  it("mudar o começo, a hora ou o espaço pede as datas de novo", async () => {
    abrir();
    await linha("1. Corte A");
    expect(lidas).toEqual([BASE]);
    expect(screen.getByText("Horário de Brasília")).toBeTruthy();
    atual = proposta({ hora: "12:30", itens: [item(1, { data: "2026-11-02T12:30" }), item(2, { data: "2026-11-05T12:30" })] });
    fireEvent.change(screen.getByLabelText("Horário"), { target: { value: "12:30" } });
    fireEvent.change(screen.getByLabelText("Espaço"), { target: { value: "3" } });
    await waitFor(() => expect(dia("Corte B").value).toBe("2026-11-05T12:30"));
    expect(lidas.slice(1)).toEqual([`${BASE}?inicio=2026-11-02&hora=12%3A30&intervalo=3&calendario=true`]); // um pedido só
    expect(screen.getByText("2 cortes, de 2 de nov. a 5 de nov.")).toBeTruthy();
  });

  it("a data do calendário só vira escolha quando algum corte tem uma", async () => {
    atual = proposta({ itens: [item(1), item(2, { do_calendario: true })] });
    abrir();
    fireEvent.click(await screen.findByRole("checkbox", { name: /Manter a data do corte/ }));
    await waitFor(() => expect(lidas[1]).toContain("calendario=false"));
  });

  it("o que falta aparece em palavras simples, uma vez, com o caminho para o corte", async () => {
    const credito = REDES.map((r) => `${r}: falta o crédito da música: Música: X`);
    atual = proposta({ itens: [item(1), item(2, { redes: REDES, problemas: credito }), item(3, { problemas: ["youtube: título vazio"] })] });
    abrir();
    const dois = await linha("2. Corte B");
    expect(within(dois).getByText("Falta no texto o crédito da música.")).toBeTruthy();
    expect(within(dois).getByRole("link", { name: "Abrir o corte: Corte B" }).getAttribute("href")).toBe("/episodios/Ep%201/cortes/2");
    expect(within(dois).queryByLabelText(/Dia e hora/)).toBeNull(); // nada nesta tela resolve
    const tres = await linha("3. Corte C");
    expect(within(tres).getByText("YouTube: falta o título.")).toBeTruthy();
    expect(screen.getByRole("status").textContent).toBe("1 corte, 2 de nov.");
    fireEvent.click(within(tres).getByRole("checkbox", { name: "YouTube" })); // sem o YouTube, o corte vai
    expect(within(tres).queryByText(/falta o título/)).toBeNull();
    expect(screen.getByRole("status").textContent).toContain("2 cortes");
  });

  it("deixar um de fora devolve o dia dele, sem mexer na data escolhida à mão", async () => {
    abrir();
    await linha("1. Corte A");
    fireEvent.change(dia("Corte C"), { target: { value: "2026-12-24T09:00" } });
    atual = proposta({ itens: [item(1, { data: "2026-11-04T18:00" }), item(2, { data: "2026-11-02T18:00" }), item(3)] });
    fireEvent.click(screen.getByRole("button", { name: "Deixar de fora: Corte A" }));
    await waitFor(() => expect(dia("Corte B").value).toBe("2026-11-02T18:00"));
    expect(lidas[1]).toContain("fora=1");
    expect(dia("Corte C").value).toBe("2026-12-24T09:00");
    fireEvent.click(screen.getByRole("button", { name: "Ver o resumo" }));
    await screen.findByRole("heading", { level: 1, name: "Confira antes de programar" });
    expect(enviados[0].corpo).toEqual({
      itens: [
        { numero: 2, data: "2026-11-02T18:00", redes: ["youtube", "tiktok"] },
        { numero: 3, data: "2026-12-24T09:00", redes: ["youtube", "tiktok"] },
      ],
    });
  });

  it("mostra o resumo de cada corte e confirma com a marca dele", async () => {
    abrir();
    await linha("1. Corte A");
    fireEvent.click(screen.getByRole("button", { name: "Ver o resumo" }));
    const titulo = await screen.findByRole("heading", { level: 1, name: "Confira antes de programar" });
    expect(document.activeElement).toBe(titulo);
    expect(enviados).toHaveLength(1); // ver o resumo não programa nada
    expect(screen.getByText(/recebe os vídeos agora, como privados/)).toBeTruthy();
    expect(screen.getByText(/^TikTok sai no horário/)).toBeTruthy();
    const um = await linha("1. Corte A");
    expect(um.textContent).toContain("Data: dia 2026-11-02T18:00");
    expect(within(um).getByRole("heading", { name: "TikTok (rascunho)" }).nextElementSibling!.textContent).toBe("Legenda");
    fireEvent.click(screen.getByRole("button", { name: "Abrir todos os textos" }));
    expect([...document.querySelectorAll("details")].every((d) => d.open)).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Programar 3 cortes" }));
    await screen.findByRole("heading", { level: 1, name: "Programando os cortes" });
    expect(enviados[1].url).toBe(BASE);
    expect(enviados[1].corpo).toMatchObject({ marca: "m1", confirmado: true });
    expect((enviados[1].corpo.itens as object[])[0]).toEqual({ numero: 1, data: "2026-11-02T18:00", redes: ["youtube", "tiktok"] });
    expect(screen.getByRole("status").textContent).toBe("Corte 2 de 3. Corte B");
  });

  it("o que o servidor recusa vai para a linha do corte", async () => {
    resumo = { status: 422, corpo: { detail: "x", recusados: [{ numero: 2, problemas: ["data: 02:30 não existe em 08/03/2026: o relógio adianta nesse dia. Use 03:30"] }] } };
    abrir();
    await linha("1. Corte A");
    fireEvent.click(screen.getByRole("button", { name: "Ver o resumo" }));
    expect((await screen.findByRole("alert")).textContent).toContain("Alguns cortes ainda não podem ser programados");
    const dois = await linha("2. Corte B");
    expect(within(dois).getByText("Neste dia o relógio adianta e 02:30 não existe. Use 03:30.")).toBeTruthy();
    fireEvent.change(dia("Corte B"), { target: { value: "2026-03-08T03:30" } });
    expect(within(dois).queryByText(/relógio adianta/)).toBeNull();
  });

  it("se algo mudou depois do resumo, nada é programado e o resumo é pedido de novo", async () => {
    confirmacao = { status: 409, corpo: { detail: "mudou" } };
    abrir();
    await linha("1. Corte A");
    fireEvent.click(screen.getByRole("button", { name: "Ver o resumo" }));
    fireEvent.click(await screen.findByRole("button", { name: "Programar 3 cortes" }));
    expect((await screen.findByRole("alert")).textContent).toContain("Algo mudou desde o resumo");
    expect(screen.getByRole("button", { name: "Ver o resumo" })).toBeTruthy();
    expect(lidas).toHaveLength(2);
  });

  it("no fim diz qual não foi e por quê, e cancela o que ainda espera", async () => {
    tarefas = [pedido({ progresso: "Programando 3 de 3: Corte C" })];
    tarefa = pedido({ estado: "pronto", mensagem: "2 de 3 programados", avisos: ["Corte 2: youtube: cota esgotada (HTTP 403)"] });
    atual = proposta({
      itens: [item(2)],
      programados: [programado(1, [naFila("youtube", "privado", { link: "https://youtu.be/x" }), naFila("tiktok", "agendado")]), programado(3, [naFila("tiktok", "agendado")])],
    });
    abrir();
    await screen.findByRole("heading", { level: 1, name: "2 de 3 cortes programados" }, { timeout: 4000 });
    expect(screen.getByRole("region", { name: "O que não deu certo" }).textContent).toBe("2. Corte B YouTube: cota esgotada (HTTP 403)");
    expect(screen.getByText("Corte A", { exact: false, selector: "h3" }).parentElement!.textContent).toContain("YouTube: enviado, privadoTikTok: espera o horário");
    expect(screen.getByRole("link", { name: "YouTube" }).getAttribute("href")).toBe("https://youtu.be/x");
    fireEvent.click(screen.getByRole("button", { name: "Cancelar Corte A" }));
    const recado = await screen.findByText("Cancelado em TikTok: Corte A. O que já foi enviado continua na rede.");
    expect(document.activeElement).toBe(recado);
    expect(enviados).toEqual([{ url: "/api/episodios/Ep%201/cortes/1/publicacao/cancelar", corpo: { redes: ["tiktok"], confirmado: true } }]);
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("2 de 3 cortes programados"); // cancelar não reescreve o que houve
    fireEvent.click(screen.getByRole("button", { name: "Programar os que faltam" }));
    expect(await linha("2. Corte B")).toBeTruthy();
  });

  it("parar no meio pede ao painel e conta o que já foi", async () => {
    tarefas = [pedido()];
    abrir();
    fireEvent.click(await screen.findByRole("button", { name: "Parar antes do próximo" }));
    expect((await screen.findByRole("button", { name: "Parando…" }) as HTMLButtonElement).disabled).toBe(true);
    expect(enviados).toEqual([{ url: "/api/tarefas/t1/cancelar", corpo: { confirmado: true } }]);
    tarefa = pedido({ estado: "cancelado", mensagem: "cancelado no meio" });
    atual = proposta({ itens: [item(3)], programados: [programado(1, [naFila("tiktok", "agendado")]), programado(2, [naFila("tiktok", "agendado")])] });
    await screen.findByRole("heading", { level: 1, name: "2 de 3 cortes programados" }, { timeout: 4000 });
    expect(screen.getByText(/O que já foi programado continua valendo/)).toBeTruthy();
  });

  it("sem conta conectada, diz isso e leva a cada corte", async () => {
    atual = proposta({ contas: [], itens: [item(1, { redes: [], livres: [], sem_conta: ["youtube"] })] });
    abrir();
    expect(await screen.findByText(/Nenhuma rede está conectada.*baixa o vídeo e copia o texto/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "Abrir o corte: Corte A" }).getAttribute("href")).toBe("/episodios/Ep%201/cortes/1");
    expect(screen.queryByRole("button", { name: "Ver o resumo" })).toBeNull();
  });

  it("nada a programar: mostra o que já está marcado", async () => {
    atual = proposta({ itens: [], programados: [programado(1, [naFila("instagram", "agendado", { erro: "sem internet" })])] });
    abrir();
    expect(await screen.findByText("Nenhum corte aprovado espera uma data.")).toBeTruthy();
    expect(screen.getByText(/segunda-feira, 2 de novembro às\s18:00/)).toBeTruthy();
    expect(screen.getByText("Instagram", { exact: false, selector: "li" }).textContent).toBe("Instagram: vai tentar de novo");
  });

  it("em inglês, o fuso de Brasília continua com o nome do resumo", async () => {
    gravarIdioma("en");
    abrir();
    expect(await screen.findByText("Brasília time")).toBeTruthy();
  });

  it("em inglês", async () => {
    gravarIdioma("en");
    atual = proposta({ fuso: "Nova York", fuso_id: "America/New_York", itens: [item(1, { problemas: ["video-final/ sem vídeo"] }), item(2)] });
    abrir();
    await screen.findByRole("heading", { level: 1, name: "Schedule the clips" });
    expect(screen.getByText("New York time")).toBeTruthy();
    expect(screen.getByText("The approved video is no longer in the folder. Approve the clip again.")).toBeTruthy();
    resumo = { status: 200, corpo: { marca: "m1", modos: { youtube: "privado", tiktok: "rascunho" }, itens: [{
      numero: 2, titulo: "Corte B", data: "2026-11-03T18:00", redes: ["youtube", "tiktok"],
      resumo: "Corte 2: Corte B\nVídeo: v.mp4 (0:42, 1080x1920)\nData: terça-feira, 03/11/2026 às 18:00 (Nova York)\nCapa: nenhuma escolhida; YouTube: a que ele escolher.\n\n" +
        "== YouTube (privado: você muda para agendado no Studio)\nTítulo: O pão\n\nTítulo: isto é a descrição\n\n== TikTok (rascunho: o texto não vai junto; cole no app)\nVídeo: minha legenda",
    }] } };
    fireEvent.click(screen.getByRole("button", { name: "See the summary" }));
    expect(await screen.findByRole("button", { name: "Schedule 1 clip" })).toBeTruthy();
    expect(document.querySelector(".prog-alto")!.textContent).toMatch(
      /^Video: v\.mp4 \(0:42, 1080x1920\)\nDate: Tuesday, November 3, 2026 at 6:00\sPM \(New York\)\nCover: none chosen; YouTube: the one it picks\.$/,
    );
    expect(screen.getByText("TikTok (draft: the text doesn't go along; paste it in the app)")).toBeTruthy();
    // O que vai para a rede é do dono: só os rótulos de campo mudam de idioma.
    expect(screen.getByText(/^Title: O pão\s+Título: isto é a descrição$/)).toBeTruthy();
    expect(screen.getByText("Vídeo: minha legenda")).toBeTruthy();
  });
});

it("o resumo em pedaços não perde nem corta nada", () => {
  const texto = "Corte 1: T\nVídeo: v\nData: d\n\n== YouTube (privado: x)\nTítulo: A\n\nUm == dois\n\n== não é rede\nfim\n\n== Instagram\ntexto";
  const { alto, redes } = partesDoResumo(texto);
  expect(alto).toBe("Vídeo: v\nData: d");
  expect(redes.map((r) => r.titulo)).toEqual(["YouTube (privado: x)", "Instagram"]);
  expect(redes[0].corpo).toBe("Título: A\n\nUm == dois\n\n== não é rede\nfim");
});

it("as falhas do lote viram número e motivo", () => {
  const avisos = ["Corte 2: youtube: conta não conectada; tiktok: recusou; tente depois", "Corte 10: o corte, o texto ou a data mudaram desde o resumo", "outra coisa"];
  expect(falhasDoLote({ avisos } as never)).toEqual([
    { numero: 2, motivo: "YouTube: não há conta conectada. TikTok: recusou; tente depois" },
    { numero: 10, motivo: "O corte mudou depois do resumo. Veja o resumo de novo." },
  ]);
});
