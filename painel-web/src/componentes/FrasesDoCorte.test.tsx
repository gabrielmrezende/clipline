import { fireEvent, render, screen } from "@testing-library/react";
import { vi } from "vitest";
import { abrirAjuste, resposta } from "../testes/abrir";
import { FrasesDoCorte } from "./FrasesDoCorte";

const palavras = (texto: string, de: number) => texto.split(" ").map((p, i) => ({ texto: p, inicio: de + i, fim: de + i + 0.8 }));
const frase = (texto: string, inicio: number, extra: object = {}) => ({
  inicio, fim: inicio + texto.split(" ").length - 0.2, texto, fora: false, em: inicio, porque_fica: "", recomeco: null, palavras: palavras(texto, inicio), soltas: [], ...extra,
});
const FRASES = [
  frase("O pão, né, é bom bom demais.", 10, { soltas: [[2, 2], [4, 4]] }),
  frase("Não é caro.", 20, { porque_fica: "ela tem “não”, e sem ela a fala pode mudar de sentido" }),
  { inicio: 11.85, fim: 11.95, texto: "tipo,", fora: true, em: null, porque_fica: "", recomeco: null, palavras: [], soltas: [] },
];

beforeEach(() => vi.stubGlobal("fetch", vi.fn(async () => resposta({ frases: FRASES }))));
afterEach(() => vi.unstubAllGlobals());

async function abrir() {
  const aoMudar = vi.fn();
  render(<FrasesDoCorte ep="Ep" n="2" sinal={0} ocupado={false} aoOuvir={vi.fn()} aoMudar={aoMudar} />);
  await abrirAjuste("O que é dito");
  await screen.findByRole("button", { name: /O pão/ });
  return aoMudar;
}

describe("Tirar uma palavra só", () => {
  it("tocar na palavra sublinhada já a marca, mostra como fica e tira só o tempo dela", async () => {
    const aoMudar = await abrir();
    fireEvent.click(screen.getByText("né,"));
    expect(screen.getByRole("button", { name: "né" }).getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByText(/A fala vai ficar assim/).textContent).toContain("O pão, é bom bom demais.");
    fireEvent.click(screen.getByRole("button", { name: "Tirar “né”" }));
    expect(aoMudar).toHaveBeenCalledWith({ tirar: [[12, 12.8]] });
  });

  it("dá para marcar mais de uma pela lista de baixo, sem mirar no texto", async () => {
    const aoMudar = await abrir();
    fireEvent.click(screen.getByRole("button", { name: /O pão/ }));
    fireEvent.click(screen.getByRole("button", { name: "né" }));
    fireEvent.click(screen.getByRole("button", { name: "bom" }));
    fireEvent.click(screen.getByRole("button", { name: "Tirar “né”, “bom”" }));
    expect(aoMudar).toHaveBeenCalledWith({ tirar: [[12, 12.8], [14, 14.8]] });
  });

  it("a palavra que já saiu aparece riscada dentro da frase, e volta por ali", async () => {
    const aoMudar = await abrir();
    expect(screen.getAllByRole("listitem")).toHaveLength(2); // a palavra tirada não vira uma linha
    expect(document.querySelector("del")!.textContent).toBe("tipo,");
    fireEvent.click(screen.getByRole("button", { name: /O pão/ }));
    fireEvent.click(screen.getByRole("button", { name: "Trazer “tipo” de volta" }));
    expect(aoMudar).toHaveBeenCalledWith({ devolver: [[11.85, 11.95]] });
  });

  it("tirando a primeira frase, mostra só como a fala passa a começar", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => resposta({ frases: [frase("O pão é bom.", 0), frase("Ele é caro.", 5)] })));
    await abrir();
    fireEvent.click(screen.getByRole("button", { name: /O pão/ }));
    expect(screen.getByText(/A fala vai ficar assim/).textContent).toBe("A fala vai ficar assim: Ele é caro.");
  });

  it("a frase que não pode sair diz por quê", async () => {
    await abrir();
    fireEvent.click(screen.getByRole("button", { name: /Não é caro/ }));
    expect(screen.getByText(/ela tem “não”/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Tirar a frase" })).toBeNull();
  });
});
