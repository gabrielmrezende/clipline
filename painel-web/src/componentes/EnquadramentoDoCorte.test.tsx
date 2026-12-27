import { fireEvent, render, screen } from "@testing-library/react";
import { vi } from "vitest";
import { abrirAjuste, resposta } from "../testes/abrir";
import { EnquadramentoDoCorte } from "./EnquadramentoDoCorte";

const FORMA = 16 / 9;
const janela = (x: number, extra: object = {}) => ({ x, y: 0.5, zoom: 1, proporcao: 9 / 16 / FORMA, topo: 0, altura: 1, ...extra });
const cena = (numero: number, tela: string, janelas: object[], extra: object = {}) => ({ numero, em: (numero - 1) * 10, dura: 10, tela, segue: false, janelas, imagem: `/q/${numero}.jpg`, ...extra });
let cenas: object;

beforeEach(() => {
  cenas = { disponivel: true, motivo: "", versao: "v1", legenda: 0.6, forma: FORMA, cenas: [
    cena(1, "cheio", [janela(0.5)], { segue: true }),
    cena(2, "dupla", [janela(0.25, { altura: 0.5, proporcao: 0.7 }), janela(0.75, { topo: 0.5, altura: 0.5, proporcao: 0.7 })]),
  ] };
  vi.stubGlobal("fetch", vi.fn(async () => resposta(cenas)));
});
afterEach(() => vi.unstubAllGlobals());

async function abrir() {
  const aoMontar = vi.fn();
  render(<EnquadramentoDoCorte ep="Ep" n="2" sinal={0} ocupado={false} aoMontar={aoMontar} />);
  await abrirAjuste("Enquadramento");
  return aoMontar;
}
const montar = () => screen.getByRole("button", { name: /^Montar com/ });

describe("Reenquadrar à mão", () => {
  it("arrastar a janela muda só a cena aberta, e só vai para o servidor o que mudou", async () => {
    const aoMontar = await abrir();
    await screen.findByRole("slider", { name: "Para os lados" });
    expect(montar()).toHaveProperty("disabled", true);
    expect(montar().textContent).toBe("Montar com o novo enquadramento");
    const palco = document.querySelector<HTMLElement>(".palco")!;
    palco.getBoundingClientRect = () => ({ width: 1000, height: 562, left: 0, top: 0, right: 1000, bottom: 562, x: 0, y: 0, toJSON: () => "" });
    const escolhida = palco.querySelector(".janela")!;
    fireEvent.pointerDown(escolhida, { pointerId: 1, clientX: 500, clientY: 200 });
    fireEvent.pointerMove(escolhida, { pointerId: 2, clientX: 0, clientY: 200 }); // o segundo dedo não puxa
    fireEvent.pointerMove(escolhida, { pointerId: 1, clientX: 600, clientY: 200 });
    fireEvent.pointerUp(escolhida, { pointerId: 1 });
    fireEvent.pointerMove(escolhida, { pointerId: 1, clientX: 900, clientY: 200 }); // solta: não anda mais
    fireEvent.click(montar());
    expect(aoMontar).toHaveBeenCalledWith("v1", [{ numero: 1, tela: "", janelas: [{ x: 0.6, y: 0.5, zoom: 1 }] }]);
  });

  it("as barras fazem o mesmo pelo teclado; Desfazer volta a cena", async () => {
    const aoMontar = await abrir();
    const lados = await screen.findByRole("slider", { name: "Para os lados" });
    expect(screen.queryByRole("slider", { name: "Para cima e para baixo" })).toBeNull(); // a janela já pega a altura toda
    fireEvent.change(screen.getByRole("slider", { name: "Aproximar" }), { target: { value: "1.5" } });
    fireEvent.change(screen.getByRole("slider", { name: "Para cima e para baixo" }), { target: { value: "0.4" } });
    fireEvent.change(lados, { target: { value: "0.3" } });
    fireEvent.click(montar());
    expect(aoMontar).toHaveBeenCalledWith("v1", [{ numero: 1, tela: "", janelas: [{ x: 0.3, y: 0.4, zoom: 1.5 }] }]);
    fireEvent.click(screen.getByRole("button", { name: "Desfazer nesta cena" }));
    expect(montar()).toHaveProperty("disabled", true);
  });

  it("em duas pessoas, escolhe qual parte mover; as mudanças de várias cenas vão numa montagem só", async () => {
    const aoMontar = await abrir();
    fireEvent.click(await screen.findByRole("button", { name: "Imagem inteira" }));
    expect(screen.getByText(/A imagem aparece toda/)).toBeTruthy();
    expect(screen.queryByRole("slider")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /Cena em 0:10/ }));
    fireEvent.click(screen.getByRole("button", { name: "Embaixo" }));
    fireEvent.change(screen.getByRole("slider", { name: "Para os lados" }), { target: { value: "0.6" } });
    expect(montar().textContent).toBe("Montar com 2 cenas mudadas");
    fireEvent.click(montar());
    expect(aoMontar).toHaveBeenCalledWith("v1", [
      { numero: 1, tela: "inteiro", janelas: [] },
      { numero: 2, tela: "", janelas: [{ x: 0.25, y: 0.5, zoom: 1 }, { x: 0.6, y: 0.5, zoom: 1 }] },
    ]);
  });

  it("sem o vídeo do episódio, diz por quê e não mostra controle nenhum", async () => {
    cenas = { disponivel: false, motivo: "O vídeo do episódio não está mais neste computador, e sem ele não dá para reenquadrar.", versao: "", legenda: 0, forma: 0, cenas: [] };
    await abrir();
    expect(await screen.findByText(/não está mais neste computador/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Montar/ })).toBeNull();
  });
});
