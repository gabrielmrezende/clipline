import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, vi } from "vitest";
import { ProvedorConfirmacao } from "../componentes/Confirmacao";
import { abrirAjuste } from "../testes/abrir";
import { haDialogo, responderDialogo } from "../testes/dialogo";
import { gravarIdioma } from "../textos";
import { VerCorte, nomeDoArquivo } from "./VerCorte";

const BASE = "/api/episodios/Ep%201/cortes/2";
const bloco = (extra: object = {}) => ({
  numero: 2, titulo: "Por que ela mudou", pasta: "02", clima: "leve", instagram: false, redes: ["youtube", "tiktok"], data: "",
  musica: "M", antes: "", depois: "", alertas: [], video_final: [], tem_guia: false, erro: null, avisos_post: [],
  video_final_desatualizado: false, montando: false, selo: "sem vídeo final", ...extra,
});
const campos = { youtube_titulo: "Título do YouTube", youtube_descricao: "Descrição longa", instagram: "Insta", tiktok: "Legenda do TikTok aqui" };
const pedido = (extra: object = {}) => ({
  id: "t1", episodio: "Ep 1", numero: 2, arquivo: "", volume_db: 0, estado: "montando", mensagem: "", avisos: [], anterior: null,
  criado: 1, terminado: null, tipo: "refazer", cortes: [2], progresso: "Trocando a música", ...extra,
});

const naFita = (numero: number, titulo: string, estado: string) => ({ numero, titulo, estado, inicio: numero * 60, fim: numero * 60 + 60, data: "", video: "1" });
const EPISODIO = {
  nome: "Ep 1", duracao: 600, aviso: null, andamento: null,
  cortes: [naFita(1, "Um", "para ver"), naFita(2, "Por que ela mudou", "para ver"), naFita(3, "Três", "aprovado"), naFita(4, "Quatro", "para ver")],
};

const FRASES = [
  { inicio: 2, fim: 4, texto: "O pão subiu.", fora: false, em: 0, porque_fica: "", recomeco: null },
  { inicio: 5, fim: 7, texto: "Deixa eu beber água.", fora: false, em: 3, porque_fica: "", recomeco: null },
  { inicio: 8, fim: 9, texto: "Eu acho que, eu acho que não.", fora: false, em: 6, porque_fica: "ela tem “não”",
    recomeco: { inicio: 8, fim: 8.4, texto: "Eu acho que," } },
  { inicio: 10, fim: 12, texto: "Isso saiu.", fora: true, em: null, porque_fica: "", recomeco: null },
];
let fotosEsperando = 0;
let noEpisodio: object = {};
let detalhe: Record<string, unknown>;
let conferencia: object;
let tarefas: object[];
let tarefa: object;
let refazer: { status: number; corpo: object };
let chamadas: { url: string; corpo: unknown }[];
const json = (corpo: unknown, status = 200) => new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } });

beforeEach(() => {
  chamadas = [];
  detalhe = { bloco: bloco(), guia: null, imagens: [], aprovacao: { estado: "aprovar", motivo: null }, montagem_desatualizada: false };
  conferencia = { feita: true, itens: [] };
  tarefas = [];
  tarefa = pedido({ estado: "pronto" });
  noEpisodio = {};
  refazer = { status: 202, corpo: pedido() };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method === "POST") chamadas.push({ url, corpo: JSON.parse(String(init.body)) });
      if (url === `${BASE}/frases`) return init?.method === "POST" ? json(pedido(), 202) : json({ frases: FRASES });
      if (url === `${BASE}/refazer`) return json(refazer.corpo, refazer.status);
      if (url === `${BASE}/aprovar`) {
        detalhe = { ...detalhe, aprovacao: { estado: "aprovado", motivo: null }, bloco: bloco({ video_final: ["corte-aprovado.mp4"] }) };
        return json({ estado: "aprovado", motivo: null });
      }
      if (url === `${BASE}/conferencia`) return json(conferencia);
      if (url === `${BASE}/post`) return json({ campos, somente_leitura: {}, credito: null, redes: ["youtube", "tiktok"], versao: "v", avisos: [], erro: null });
      if (url === BASE) return json(detalhe);
      if (url === "/api/inicio") return json({ passos: [], pedidos: [], pode_fazer: true, videos: [], episodios: [{ ...EPISODIO, fotos_esperando: fotosEsperando, ...noEpisodio }] });
      if (url === "/api/tarefas") return json(tarefas);
      if (url === "/api/tarefas/t1") return json(tarefa);
      return json({ detail: `sem resposta para ${url}` }, 404);
    }),
  );
  vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue(undefined);
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
});
afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.localStorage.clear();
});

async function abrir() {
  render(
    <MemoryRouter initialEntries={["/episodios/Ep%201/cortes/2"]}>
      <ProvedorConfirmacao>
        <Routes>
          <Route path="/episodios/:ep/cortes/:n" element={<VerCorte />} />
        </Routes>
      </ProvedorConfirmacao>
    </MemoryRouter>,
  );
  await screen.findByRole("heading", { level: 1, name: "Por que ela mudou" });
}

describe("Tela do corte", () => {
  it("vídeo, posição e só duas decisões; nada da edição avançada", async () => {
    await abrir();
    expect(document.querySelector("video")!.getAttribute("src")).toContain(`${BASE}/video?v=`);
    expect(screen.getByText("Corte 2 de 4")).toBeTruthy();
    expect(document.querySelectorAll(".fita-corte[data-aceso]")).toHaveLength(1); // a fita diz onde este corte está
    expect(screen.getByRole("link", { name: "Próximo corte: Três" }).getAttribute("href")).toBe("/episodios/Ep%201/cortes/3");
    expect(screen.getByRole("button", { name: "Aprovar" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Refazer" })).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Trecho" })).toBeNull();
  });

  it("tocar numa frase mostra como fica e tira pelo tempo dela", async () => {
    await abrir();
    const caixa = document.querySelector<HTMLDetailsElement>("details.frases")!;
    caixa.open = true;
    fireEvent(caixa, new Event("toggle"));
    fireEvent.click(await screen.findByRole("button", { name: /Deixa eu beber água/ }));
    expect(screen.getByText(/A fala vai ficar assim/).textContent).toContain("O pão subiu.");
    fireEvent.click(screen.getByRole("button", { name: "Tirar a frase" }));
    await waitFor(() => expect(chamadas).toEqual([{ url: `${BASE}/frases`, corpo: { confirmado: true, tirar: [[5, 7]] } }]));
  });

  it("frase que muda o sentido só mostra o motivo; o começo repetido pode sair, e a tirada pode voltar", async () => {
    await abrir();
    const caixa = document.querySelector<HTMLDetailsElement>("details.frases")!;
    caixa.open = true;
    fireEvent(caixa, new Event("toggle"));
    fireEvent.click(await screen.findByRole("button", { name: /eu acho que não/ }));
    expect(screen.getByText(/não pode sair: ela tem “não”/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Tirar a frase" })).toBeNull();
    expect(screen.getByRole("button", { name: "Tirar só o começo repetido" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Isso saiu/ }));
    fireEvent.click(screen.getByRole("button", { name: "Trazer de volta" }));
    await waitFor(() => expect(chamadas).toEqual([{ url: `${BASE}/frases`, corpo: { confirmado: true, devolver: [[10, 12]] } }]));
  });

  it("aprovar num clique e seguir para o próximo que ainda espera", async () => {
    await abrir();
    fireEvent.click(screen.getByRole("button", { name: "Aprovar" }));
    expect((await screen.findByRole("link", { name: "Ver o próximo Quatro" })).getAttribute("href")).toBe("/episodios/Ep%201/cortes/4");
    expect(chamadas).toEqual([{ url: `${BASE}/aprovar`, corpo: { confirmado: true } }]);
    expect(screen.queryByRole("button", { name: "Aprovar" })).toBeNull();
  });

  it("aprovado o último, o passo seguinte é programar os aprovados", async () => {
    noEpisodio = { cortes: [naFita(1, "Um", "aprovado"), naFita(2, "Por que ela mudou", "para ver")], para_programar: 1, programados: 0 };
    await abrir();
    expect(screen.queryByRole("link", { name: /^Programar/ })).toBeNull(); // antes de aprovar, um caminho só
    noEpisodio = { ...noEpisodio, para_programar: 2 };
    fireEvent.click(screen.getByRole("button", { name: "Aprovar" }));
    const programar = await screen.findByRole("link", { name: "Programar os 2 aprovados" });
    expect(programar.getAttribute("href")).toBe("/episodios/Ep%201/programar");
  });

  it("baixar o vídeo, com um nome que se reconhece no celular", async () => {
    await abrir();
    const baixar = screen.getByRole("link", { name: "Baixar o vídeo" });
    expect(baixar.getAttribute("href")).toContain(`${BASE}/video?v=`);
    expect(baixar.getAttribute("download")).toBe("02 Por que ela mudou.mp4");
    expect(nomeDoArquivo(7, 'E a "PEC": sim/não?')).toBe("07 E a PEC simnão.mp4");
  });

  it("fotos esperando o ok: coloca daqui e mostra onde acompanhar", async () => {
    fotosEsperando = 1;
    await abrir();
    fotosEsperando = 0;
    expect(screen.getByText(/^1 foto escolhida espera o seu ok/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Colocar nos cortes" }));
    expect(await screen.findByText("sem resposta para /api/episodios/Ep%201/continuar")).toBeTruthy(); // o erro aparece e dá para tentar de novo
    expect((screen.getByRole("button", { name: "Colocar nos cortes" }) as HTMLButtonElement).disabled).toBe(false);
  });

  it("enquanto carrega, já mostra a capa e o título que a pessoa tocou", async () => {
    render(
      <MemoryRouter initialEntries={[{ pathname: "/episodios/Ep%201/cortes/2", state: { capa: "/capa.jpg", titulo: "Por que ela mudou" } }]}>
        <Routes>
          <Route path="/episodios/:ep/cortes/:n" element={<VerCorte />} />
        </Routes>
      </MemoryRouter>,
    );
    expect(screen.getByRole("heading", { level: 1, name: "Por que ela mudou" })).toBeTruthy();
    expect(document.querySelector(".ver-quadro img")!.getAttribute("src")).toBe("/capa.jpg");
    await screen.findByRole("button", { name: "Aprovar" });
    expect(document.querySelector("video")!.getAttribute("poster")).toBe("/capa.jpg");
  });

  it("não aprova com as imagens desatualizadas", async () => {
    detalhe = { ...detalhe, montagem_desatualizada: true };
    await abrir();
    expect((screen.getByRole("button", { name: "Aprovar" }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText(/Refaça antes de aprovar/)).toBeTruthy();
  });

  it("refazer com as próprias palavras mostra o andamento e o fim", async () => {
    await abrir();
    fireEvent.click(screen.getByRole("button", { name: "Refazer" }));
    const enviar = screen.getByRole("button", { name: "Refazer com este pedido" }) as HTMLButtonElement;
    expect(enviar.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("O que mudar neste corte?"), { target: { value: "mais curto" } });
    fireEvent.click(enviar);
    expect(await screen.findByText("Trocando a música")).toBeTruthy();
    expect(document.querySelector("video")).toBeNull(); // solta o arquivo para a troca
    expect(chamadas[0]).toEqual({ url: `${BASE}/refazer`, corpo: { texto: "mais curto" } });
    expect(await screen.findByText("Corte refeito. Assista de novo.", {}, { timeout: 4000 })).toBeTruthy();
    expect(document.querySelector("video")).toBeTruthy();
  });

  it("os botões prontos mandam só o nome deles", async () => {
    await abrir();
    fireEvent.click(screen.getByRole("button", { name: "Refazer" }));
    fireEvent.click(screen.getByRole("button", { name: "Outra música" }));
    await waitFor(() => expect(chamadas[0]?.corpo).toEqual({ botao: "outra-musica" }));
  });

  it("sem agente instalado: diz o que fazer e guarda o texto", async () => {
    refazer = { status: 422, corpo: { detail: "Instale o Claude Code ou o Codex." } };
    await abrir();
    fireEvent.click(screen.getByRole("button", { name: "Refazer" }));
    const campo = screen.getByLabelText("O que mudar neste corte?") as HTMLTextAreaElement;
    fireEvent.change(campo, { target: { value: "mais curto" } });
    fireEvent.click(screen.getByRole("button", { name: "Refazer com este pedido" }));
    expect(await screen.findByText("Instale o Claude Code ou o Codex.")).toBeTruthy();
    expect(campo.value).toBe("mais curto");
  });

  it("falha ao refazer: o motivo aparece e o corte de antes volta", async () => {
    tarefas = [pedido()];
    tarefa = pedido({ estado: "erro", mensagem: "não há outra música baixada" });
    await abrir();
    expect(await screen.findByText("Não há outra música baixada", {}, { timeout: 4000 })).toBeTruthy();
    expect(screen.getByText(/O corte continua como estava/)).toBeTruthy();
  });

  it("precisa de revisão: o motivo abre o aviso, em uma frase e sem repetir na lista", async () => {
    const motivo = "não se ouve \"o pão\" em 0:06.2";
    noEpisodio = { cortes: [naFita(1, "Um", "para ver"), { ...naFita(2, "Por que ela mudou", "revisar"), motivo }] };
    conferencia = { feita: true, itens: [{ grave: true, mensagem: motivo, conserto: "", em: 6.2 }, { grave: false, mensagem: "o corte está mudo", conserto: "", em: null }] };
    await abrir();
    const aviso = await screen.findByRole("region", { name: "Precisa de revisão" });
    expect(aviso.querySelector("p")!.textContent).toBe("Não se ouve \"o pão\" em 0:06.2");
    expect(within(aviso).getAllByRole("listitem").map((li) => li.textContent)).toEqual(["O corte está mudo"]);
    expect(screen.getByRole("button", { name: "Aprovar" })).toBeTruthy(); // quem decide é a pessoa
  });

  it("precisa de revisão sem motivo gravado ainda diz o que fazer", async () => {
    noEpisodio = { cortes: [naFita(2, "Por que ela mudou", "revisar")] };
    await abrir();
    expect(screen.getByRole("region", { name: "Precisa de revisão" }).querySelector("p")!.textContent).toBeTruthy();
  });

  it("o que a esteira corrigiu na legenda aparece com o motivo e o tempo; sem correções, nada", async () => {
    detalhe = { ...detalhe, correcoes: [
      { tempo: 12, antes: "Wikipedia", depois: "Wikipédia", motivo: "confere com o glossário" },
      { tempo: null, antes: "Jáder", depois: "Jader", motivo: "" },
    ] };
    await abrir();
    const secao = screen.getByRole("region", { name: /legenda/i });
    expect(secao.textContent).toContain("Wikipedia");
    expect(secao.textContent).toContain("Wikipédia");
    expect(secao.textContent).toMatch(/confere com o glossário/i);
    fireEvent.click(within(secao).getByRole("button", { name: "Ir para 0:12" }));
    expect(document.querySelector("video")!.currentTime).toBe(11.5);
    expect(within(secao).getAllByRole("button")).toHaveLength(1);
  });

  it("sem o campo de correções, a tela não fala delas", async () => {
    await abrir();
    expect(document.querySelector(".ver-corrigi")).toBeNull();
  });

  it("o pacote para postar à mão é um arquivo só", async () => {
    await abrir();
    const pacote = screen.getByRole("link", { name: "Baixar tudo para postar à mão" });
    expect(pacote.getAttribute("href")).toContain(`${BASE}/pacote.zip`);
    expect(pacote.hasAttribute("download")).toBe(true);
  });

  it("num corte aprovado, mudar a fala pede confirmação antes", async () => {
    detalhe = { ...detalhe, bloco: bloco({ video_final: ["corte-aprovado.mp4"] }), aprovacao: { estado: "aprovado", motivo: null } };
    await abrir();
    await abrirAjuste("O que é dito");
    fireEvent.click(await screen.findByRole("button", { name: /Deixa eu beber água/ }));
    fireEvent.click(screen.getByRole("button", { name: "Tirar a frase" }));
    await waitFor(() => expect(haDialogo()).toBe(true));
    responderDialogo(false);
    await waitFor(() => expect(haDialogo()).toBe(false));
    expect(chamadas).toEqual([]);
    fireEvent.click(screen.getByRole("button", { name: "Tirar a frase" }));
    await waitFor(() => expect(haDialogo()).toBe(true));
    responderDialogo(true);
    await waitFor(() => expect(chamadas).toEqual([{ url: `${BASE}/frases`, corpo: { confirmado: true, tirar: [[5, 7]] } }]));
  });

  it("em inglês, o que o servidor escreveu também muda de idioma", async () => {
    gravarIdioma("en");
    noEpisodio = { cortes: [{ ...naFita(2, "Por que ela mudou", "revisar"), motivo: "o corte está mudo" }] };
    tarefas = [pedido()];
    tarefa = pedido({ estado: "erro", mensagem: "não há outra música baixada para o clima leve" });
    await abrir();
    expect(await screen.findByText("Changing the music")).toBeTruthy();
    expect(await screen.findByText("There is no other downloaded music for the mood leve", {}, { timeout: 4000 })).toBeTruthy();
    expect(screen.getByRole("region", { name: "Needs review" }).textContent).toContain("The clip is silent");
  });

  it("conferência: o tempo leva o vídeo até lá", async () => {
    conferencia = { feita: true, itens: [{ grave: false, mensagem: "30 s sem mudar a imagem", conserto: "", em: 12 }] };
    await abrir();
    const secao = await screen.findByRole("region", { name: "Vale olhar antes de aprovar" });
    fireEvent.click(within(secao).getByRole("button", { name: "Ir para 0:12" }));
    expect(document.querySelector("video")!.currentTime).toBe(11.5);
  });

  it("problema grave: o corte precisa de revisão, e a tela diz o que fazer", async () => {
    const mensagem = "a pessoa errada está na tela em 0:41: aparece quem ouve";
    noEpisodio = { cortes: [{ ...naFita(2, "Por que ela mudou", "revisar"), motivo: mensagem }] };
    conferencia = { feita: true, itens: [{ grave: true, mensagem, conserto: "ajuste o enquadramento", em: 41 }] };
    await abrir();
    const secao = await screen.findByRole("region", { name: "Precisa de revisão" });
    expect(within(secao).getByText(/A pessoa errada está na tela.*O que fazer: ajuste o enquadramento\./)).toBeTruthy();
  });

  it("textos por rede, com copiar", async () => {
    const copiar = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(window.navigator, "clipboard", { value: { writeText: copiar }, configurable: true });
    await abrir();
    expect(await screen.findByText("Legenda do TikTok aqui")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Instagram" })).toBeNull(); // o corte não vai para lá
    fireEvent.click(screen.getByRole("button", { name: "Copiar" }));
    await waitFor(() => expect(copiar).toHaveBeenCalledWith("Legenda do TikTok aqui"));
    fireEvent.click(screen.getByRole("button", { name: "YouTube" }));
    expect(screen.getByText("Título do YouTube")).toBeTruthy();
  });

  it("vídeo do dono em video-final: já conta como aprovado", async () => {
    detalhe = { ...detalhe, bloco: bloco({ video_final: ["meu.mp4"] }), aprovacao: { estado: "bloqueado", motivo: "seu" } };
    await abrir();
    expect(screen.getByText("Aprovado")).toBeTruthy();
    expect(document.querySelector("video")!.getAttribute("src")).toBe(`${BASE}/video-final/meu.mp4`);
  });

  it("edição avançada: liga, fica lembrada e volta", async () => {
    await abrir();
    fireEvent.click(screen.getByRole("button", { name: "Edição avançada" }));
    expect(await screen.findByRole("heading", { name: "Informações" })).toBeTruthy();
    expect(window.localStorage.getItem("clipline.avancado")).toBe("1");
    fireEvent.click(screen.getByRole("button", { name: "Voltar à tela simples" }));
    expect(await screen.findByRole("button", { name: "Aprovar" })).toBeTruthy();
    expect(window.localStorage.getItem("clipline.avancado")).toBeNull();
  });
});
