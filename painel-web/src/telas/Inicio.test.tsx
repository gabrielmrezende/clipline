import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, vi } from "vitest";
import { Inicio as DadosInicio } from "../api";
import { ESPERA_ANDANDO_MS, Inicio, trabalhos } from "./Inicio";

const LINK = "https://youtu.be/abcdefghijk";
const PASSOS = ["video", "transcricao", "vozes", "cortes", "preparar", "imagens", "montar", "conferir"];

const corte = (numero: number, estado: string, extra: object = {}) => ({
  numero,
  titulo: `Título ${numero}`,
  inicio: numero * 100,
  fim: numero * 100 + 65,
  data: "",
  estado,
  video: "1",
  ...extra,
});
const episodio = (extra: object = {}) => ({
  nome: "Conversa 01 - Ana",
  duracao: 3600,
  cortes: [corte(1, "para ver"), corte(2, "aprovado"), corte(3, "erro", { video: null })],
  aviso: null,
  andamento: null,
  ...extra,
});
const pedido = (extra: object = {}) => ({ id: "p1", alvo: LINK, titulo: "Entrevista", estado: "fazendo", mensagem: "Pegar o vídeo: 42%", episodio: "", ...extra });
const andamento = (extra: object = {}) => ({
  estado: "fazendo",
  passo: "montar",
  mensagem: "Montar os vídeos: corte 2 de 6",
  avisos: [],
  pedido: "p1",
  vivo: true,
  ...extra,
});
const dados = (extra: object = {}) =>
  ({ passos: PASSOS, pedidos: [], episodios: [], pode_fazer: true, videos: [], ...extra }) as unknown as DadosInicio;

let inicio: DadosInicio;
let consulta: { status: number; corpo: object };
let chamadas: { url: string; corpo: Record<string, unknown> }[];

const json = (corpo: unknown, status = 200) => new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } });

beforeEach(() => {
  chamadas = [];
  inicio = dados();
  consulta = { status: 200, corpo: { titulo: "Entrevista", canal: "Canal da Ana", canal_id: "UC1", duracao: 3725, autorizado: true } };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      if (url === "/api/inicio") return json(inicio);
      chamadas.push({ url, corpo: JSON.parse(String(init?.body ?? "{}")) });
      if (url === "/api/fazer/consultar") return json(consulta.corpo, consulta.status);
      return json(pedido({ estado: "na fila" }), 202);
    }),
  );
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  window.localStorage.clear();
});

async function abrir() {
  render(
    <MemoryRouter>
      <Inicio />
    </MemoryRouter>,
  );
  await waitFor(() => expect(screen.queryByText("Carregando os episódios…")).toBeNull());
}
async function colar(link = LINK) {
  fireEvent.change(screen.getByLabelText("Link do vídeo"), { target: { value: link } });
  fireEvent.click(screen.getByRole("button", { name: "Fazer os cortes" }));
}

describe("Tela inicial", () => {
  it("vazia: explica o que vai aparecer", async () => {
    await abrir();
    expect(screen.getByText(/A conversa inteira aparece aqui numa fita/)).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Fazendo agora" })).toBeNull();
  });

  it("canal liberado: colar o link já começa", async () => {
    await abrir();
    fireEvent.change(screen.getByLabelText("Quantos cortes"), { target: { value: "5" } });
    await colar(` ${LINK} `);
    await waitFor(() => expect(chamadas).toHaveLength(2));
    expect(chamadas[1]).toEqual({ url: "/api/fazer", corpo: { alvo: LINK, quantos: 5, direito: false, fotos: true, sobre: "" } });
    await waitFor(() => expect((screen.getByLabelText("Link do vídeo") as HTMLInputElement).value).toBe(""));
  });

  it("canal desconhecido: só baixa depois do sim", async () => {
    consulta.corpo = { ...consulta.corpo, autorizado: false };
    await abrir();
    await colar();
    const pergunta = await screen.findByRole("group", { name: /Entrevista 1:02:05/ });
    expect(document.activeElement).toBe(pergunta);
    expect(pergunta.textContent).toContain("Este vídeo é do canal Canal da Ana.");
    expect(pergunta.textContent).toContain('canais = ["UC1"]');
    expect(chamadas).toHaveLength(1);
    fireEvent.click(within(pergunta).getByRole("button", { name: "Sim, fazer os cortes" }));
    await waitFor(() => expect(chamadas[1]?.corpo).toEqual({ alvo: LINK, quantos: null, direito: true, fotos: true, sobre: "" }));
  });

  it("assunto: vai junto com o pedido e some do campo depois", async () => {
    await abrir();
    const campo = () => screen.getByLabelText(/Sobre o quê\?/) as HTMLInputElement;
    fireEvent.change(campo(), { target: { value: "  impostos e pão " } });
    await colar();
    await waitFor(() => expect(chamadas[1]?.corpo).toMatchObject({ alvo: LINK, sobre: "impostos e pão" }));
    await waitFor(() => expect(campo().value).toBe(""));
  });

  it("o que não apareceu na conversa fica escrito no episódio", async () => {
    inicio = dados({ episodios: [episodio({ sobre: "impostos e pão", sem_assunto: ["pão"] })] });
    await abrir();
    expect(screen.getByText("Não achei trecho sobre: pão.")).toBeTruthy();
  });

  it("continuar um pedido que nem virou episódio mantém o assunto e a conta", async () => {
    inicio = dados({ pedidos: [pedido({ estado: "erro", mensagem: "sem internet", quantos: 3, sobre: "impostos", fotos: false })] });
    await abrir();
    fireEvent.click(screen.getByRole("button", { name: "Continuar" }));
    await waitFor(() =>
      expect(chamadas[0]).toEqual({ url: "/api/fazer", corpo: { alvo: LINK, quantos: 3, direito: true, fotos: false, sobre: "impostos" } }));
  });

  it("cancelar volta ao link sem baixar", async () => {
    consulta.corpo = { ...consulta.corpo, autorizado: false };
    await abrir();
    await colar();
    fireEvent.click(await screen.findByRole("button", { name: "Cancelar" }));
    expect((screen.getByLabelText("Link do vídeo") as HTMLInputElement).value).toBe(LINK);
    expect(chamadas).toHaveLength(1);
  });

  it("erro do site aparece na tela", async () => {
    consulta = { status: 422, corpo: { detail: "este vídeo é privado" } };
    await abrir();
    await colar();
    expect(await screen.findByText("este vídeo é privado")).toBeTruthy();
  });

  it("vídeo do computador e painel de outra pasta", async () => {
    inicio = dados({ videos: ["C:\\canal\\1 - Programas\\Conversa.mp4"] });
    await abrir();
    fireEvent.change(screen.getByLabelText("Ou use um vídeo deste computador"), { target: { value: inicio.videos[0] } });
    await waitFor(() => expect(chamadas[1]?.corpo.alvo).toBe(inicio.videos[0]));
    inicio = dados({ pode_fazer: false });
    act(() => void document.dispatchEvent(new Event("visibilitychange")));
    expect(await screen.findByText(/está mostrando outra pasta/)).toBeTruthy();
  });

  it("andamento em palavras simples, e a tela se atualiza sozinha", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    inicio = dados({ pedidos: [pedido()] });
    await abrir();
    expect(screen.getByText(/Pegando o vídeo/).textContent).toContain("42%");
    inicio = dados({ pedidos: [pedido()], episodios: [episodio({ andamento: andamento() })] });
    await act(() => vi.advanceTimersByTimeAsync(ESPERA_ANDANDO_MS));
    const linha = document.querySelector(".trabalho")!;
    expect(linha.textContent).toContain("Montando os vídeos 2/6");
    expect(linha.textContent).toContain("Passo 7 de 8");
  });

  it("parar e continuar", async () => {
    inicio = dados({ pedidos: [pedido()] });
    await abrir();
    inicio = dados({ pedidos: [pedido({ estado: "interrompido" })], episodios: [episodio({ andamento: andamento({ estado: "interrompido", vivo: false }) })] });
    fireEvent.click(screen.getByRole("button", { name: "Parar" }));
    expect(await screen.findByText(/Parou no meio. O que já ficou pronto está guardado/)).toBeTruthy();
    expect(chamadas[0].url).toBe("/api/fazer/p1/parar");
    fireEvent.click(screen.getByRole("button", { name: "Continuar" }));
    await waitFor(() => expect(chamadas[1]?.url).toBe("/api/episodios/Conversa%2001%20-%20Ana/continuar"));
  });

  it("fotos: a opção fica à vista, e a escolha é lembrada", async () => {
    await abrir();
    const opcao = () => screen.getByRole("checkbox", { name: /Colocar fotos que combinam com a fala/ }) as HTMLInputElement;
    expect(opcao().checked).toBe(true);
    fireEvent.click(opcao());
    await colar();
    await waitFor(() => expect(chamadas[1]?.corpo.fotos).toBe(false));
    cleanup();
    await abrir();
    expect(opcao().checked).toBe(false);
  });

  it("fotos já escolhidas: um clique coloca nos cortes do episódio", async () => {
    inicio = dados({ episodios: [episodio({ fotos_esperando: 8 })] });
    await abrir();
    expect(screen.getByText(/^8 fotos escolhidas esperam o seu ok/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Colocar nos cortes" }));
    expect(await screen.findByText(/^Colocando as fotos/)).toBeTruthy();
    expect(chamadas).toEqual([{ url: "/api/episodios/Conversa%2001%20-%20Ana/continuar", corpo: { confirmado: true, fotos: true } }]);
  });

  it("sem foto esperando, nada aparece", async () => {
    inicio = dados({ episodios: [episodio({ fotos_esperando: 0 })] });
    await abrir();
    expect(screen.queryByRole("button", { name: "Colocar nos cortes" })).toBeNull();
  });

  it("aprovados sem data: o convite para programar, sem aparecer à toa", async () => {
    const marcados = (nome: string, para_programar: number, programados: number) => episodio({ nome, para_programar, programados });
    inicio = dados({ episodios: [marcados("Ep 1", 6, 0), marcados("Ep 2", 2, 4), marcados("Ep 3", 0, 1), marcados("Ep 4", 0, 0)] });
    await abrir();
    const convites = screen.getAllByRole("link", { name: /^Programar|programado/ });
    expect(convites.map((a) => [a.textContent, a.getAttribute("href")])).toEqual([
      ["Programar os 6 aprovados", "/episodios/Ep%201/programar"],
      ["Programar os 2 que faltam", "/episodios/Ep%202/programar"],
      ["Ver o programado", "/episodios/Ep%203/programar"],
    ]);
  });

  it("episódio: fita com o resumo, capas com o estado e o link", async () => {
    inicio = dados({ episodios: [episodio()] });
    await abrir();
    expect(screen.getByRole("img", { name: "3 cortes em 1:00:00 de conversa" })).toBeTruthy();
    expect(screen.getByText("1 para ver, 1 aprovado, 1 com erro")).toBeTruthy();
    const capa = screen.getByRole("link", { name: /1\. Título 1/ });
    expect(capa.getAttribute("href")).toBe("/episodios/Conversa%2001%20-%20Ana/cortes/1");
    expect(capa.textContent).toContain("Para ver");
    fireEvent.focus(capa);
    expect(document.querySelectorAll(".fita-corte[data-aceso]")).toHaveLength(1);
  });

  it("o corte que precisa de revisão diz isso na capa, com o motivo", async () => {
    inicio = dados({ episodios: [episodio({ cortes: [corte(1, "para ver", { revisao: "a tela está vazia em 0:12" }), corte(2, "para ver")] })] });
    abrir();
    expect((await screen.findByText("Precisa de revisão")).title).toBe("a tela está vazia em 0:12");
    expect(screen.getAllByText("Para ver")).toHaveLength(1);
  });

  it("o próximo corte para ver fica no topo, com a conta dos que esperam", async () => {
    inicio = dados({ episodios: [episodio({ cortes: [corte(1, "aprovado"), corte(2, "para ver"), corte(3, "para ver"), corte(4, "para ver", { video: null })] })] });
    await abrir();
    const atalho = screen.getByRole("link", { name: /2 cortes esperam você/ });
    expect(atalho.getAttribute("href")).toBe("/episodios/Conversa%2001%20-%20Ana/cortes/2");
    expect(atalho.textContent).toContain("Título 2");
  });

  it("parar o mouse na capa toca o corte sem som; sair para", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    inicio = dados({ episodios: [episodio()] });
    await abrir();
    const capa = screen.getByRole("link", { name: /1\. Título 1/ });
    fireEvent.pointerEnter(capa, { pointerType: "mouse" });
    expect(capa.querySelector("video")).toBeNull();
    await act(() => vi.advanceTimersByTimeAsync(400));
    expect(capa.querySelector("video")!.muted).toBe(true);
    fireEvent.pointerLeave(capa);
    expect(capa.querySelector("video")).toBeNull();
  });

  it("em inglês quando o navegador ou a pessoa pede", async () => {
    window.localStorage.setItem("clipline.idioma", "en");
    inicio = dados({ episodios: [episodio()] });
    render(
      <MemoryRouter>
        <Inicio />
      </MemoryRouter>,
    );
    expect(screen.getByRole("heading", { name: "Paste the episode link" })).toBeTruthy();
    expect(await screen.findByText("1 to watch, 1 approved, 1 failed")).toBeTruthy();
  });
});

describe("trabalhos", () => {
  it("um pedido antigo que parou não fala pelo episódio que já andou", () => {
    const velho = pedido({ estado: "erro", episodio: "Conversa 01 - Ana" });
    expect(trabalhos(dados({ pedidos: [velho], episodios: [episodio({ andamento: andamento({ estado: "pronto", vivo: false }) })] }))).toEqual([]);
    const peloTerminal = trabalhos(dados({ episodios: [episodio({ andamento: andamento({ pedido: "" }) })] }));
    expect(peloTerminal.map((t) => [t.estado, t.passo, t.pedido])).toEqual([["fazendo", "montar", null]]);
  });
  it("pronto sai da lista", () => {
    expect(trabalhos(dados({ pedidos: [pedido({ estado: "pronto" })] }))).toEqual([]);
  });
});
