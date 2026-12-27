import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { vi } from "vitest";
import { abrirAjuste, resposta } from "../testes/abrir";
import { FotosDoCorte } from "./FotosDoCorte";

const candidata = (autor: string) => ({ titulo: "t", miniatura: "", autor, licenca: "CC BY 4.0", pagina: null, largura: 1, altura: 1 });
const momento = (chave: string, extra: object = {}) => ({
  chave, inicio: 4, fim: 7, fala: "a gente foi até a ponte", tipo: "foto", nome: "Ponte", busca: "", titulo: "", veiculo: "", data: "", prompt: "",
  aprovado: false, descartar: false, motivo: "", candidatas: [candidata("Ana"), candidata("Bia")], escolhas: [2], fotos_prontas: [`${chave}-1.jpg`],
  ia: [], pessoa_citada: null, no_video: `${chave}-1.jpg`, prontas: [`${chave}-1.jpg`], inicio_tela: 65, fim_tela: 68, vejo: "Uma ponte de pedra",
  combina: "A fala cita a ponte, e a foto mostra ela inteira.", ...extra,
});
const SEM_FOTO = momento("momento-2", { nome: "Feira", escolhas: [], fotos_prontas: [], prontas: [], no_video: null, motivo: "só há fotos do logotipo", descartar: true, combina: "", vejo: "" });

let momentos: object[];
let chamadas: { url: string; corpo: unknown }[];

beforeEach(() => {
  chamadas = [];
  momentos = [momento("momento-1"), SEM_FOTO];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    if (init?.method !== "PUT") return resposta({ versao: "v1", momentos, montagem_desatualizada: false });
    const corpo = JSON.parse(String(init.body));
    chamadas.push({ url, corpo });
    return resposta({ versao: "v2", montagem_desatualizada: corpo.descartar, momento: momento("momento-1", { descartar: corpo.descartar, no_video: corpo.descartar ? null : "momento-1-1.jpg" }) });
  }));
});
afterEach(() => vi.unstubAllGlobals());

async function abrir() {
  const [aoMudar, aoMontar] = [vi.fn(), vi.fn()];
  render(<FotosDoCorte ep="Ep" n="2" sinal={0} ocupado={false} aoMudar={aoMudar} aoMontar={aoMontar} />);
  await abrirAjuste("Fotos e imagens");
  return { aoMudar, aoMontar };
}

describe("Fotos do corte", () => {
  it("mostra por que cada foto foi escolhida, de quem ela é, e o momento que ficou sem", async () => {
    await abrir();
    expect((await screen.findByAltText("Uma ponte de pedra")).getAttribute("src")).toBe("/api/episodios/Ep/cortes/2/imagens/momento-1-1.jpg");
    expect(screen.getByText("A fala cita a ponte, e a foto mostra ela inteira.")).toBeTruthy();
    expect(screen.getByText("Bia, CC BY 4.0")).toBeTruthy(); // a escolhida é a segunda candidata
    expect(screen.getByText("1:05")).toBeTruthy();
    const sem = screen.getByRole("heading", { name: "1 momento ficou sem imagem" }).parentElement!;
    expect(within(sem).getByRole("listitem").textContent).toBe("Feira (1:05): só há fotos do logotipo");
    expect(screen.queryByRole("button", { name: /Montar/ })).toBeNull();
  });

  it("tirar grava com a versão lida, avisa a tela e só então oferece montar; dá para pôr de volta", async () => {
    const { aoMudar, aoMontar } = await abrir();
    fireEvent.click(await screen.findByRole("button", { name: "Tirar do vídeo: Ponte" }));
    fireEvent.click(await screen.findByRole("button", { name: "Montar com esta mudança" }));
    expect(chamadas).toEqual([{ url: "/api/episodios/Ep/cortes/2/momentos/momento-1", corpo: { versao: "v1", descartar: true } }]);
    expect(aoMudar).toHaveBeenCalledTimes(1);
    expect(aoMontar).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("button", { name: "Pôr de volta: Ponte" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: /Montar/ })).toBeNull());
    expect(chamadas[1].corpo).toEqual({ versao: "v2", descartar: false });
  });

  it("sem motivo escrito, diz o passo que falta", async () => {
    momentos = [
      { ...SEM_FOTO, chave: "a", nome: "Rua", motivo: "", descartar: false, escolhas: [1] },
      { ...SEM_FOTO, chave: "b", nome: "Mar", motivo: "", descartar: false },
      { ...SEM_FOTO, chave: "c", nome: "Robô", motivo: "", descartar: false, tipo: "ia" },
    ];
    await abrir();
    expect(await screen.findByText("Nenhuma imagem entrou neste corte.")).toBeTruthy();
    expect(screen.getAllByRole("listitem").map((li) => li.textContent!.split(": ")[1])).toEqual([
      "a foto está escolhida e falta baixar", "a busca ainda não trouxe uma foto", "a imagem de IA espera a sua aprovação",
    ]);
  });

  it("um corte sem momento de imagem diz isso", async () => {
    momentos = [];
    await abrir();
    expect(await screen.findByText("Este corte não tem momento de imagem.")).toBeTruthy();
  });
});
