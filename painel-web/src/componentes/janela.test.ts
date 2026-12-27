import type { CenaDoCorte, JanelaDoQuadro } from "../api";
import { mover, paraMandar, retangulo, trocarTela } from "./janela";

const FORMA = 16 / 9;
const cheia: JanelaDoQuadro = { x: 0.5, y: 0.5, zoom: 1, proporcao: 9 / 16 / FORMA, topo: 0, altura: 1 };
const cena = (extra: Partial<CenaDoCorte> = {}): CenaDoCorte => ({ numero: 1, em: 0, dura: 10, tela: "cheio", segue: false, imagem: "/q.jpg", janelas: [cheia], ...extra });

describe("a janela sobre o quadro original", () => {
  it("na tela cheia pega a altura toda e só um terço da largura", () => {
    const r = retangulo(cheia);
    expect(r.altura).toBe(1);
    expect(r.largura).toBeCloseTo(0.3164, 3);
    expect(r.esquerda).toBeCloseTo(0.3418, 3);
  });

  it("num vídeo mais estreito que a tela, encolhe para caber na largura", () => {
    expect(retangulo({ ...cheia, proporcao: 1.25 })).toEqual({ esquerda: 0, topo: expect.closeTo(0.1, 5), largura: 1, altura: 0.8 });
  });

  it("arrastar não passa da borda, e aproximar abre folga para cima e para baixo", () => {
    expect(mover(cheia, { x: 2 }).x).toBeCloseTo(1 - 0.3164 / 2, 3);
    expect(mover(cheia, { y: 0 }).y).toBe(0.5); // sem folga na altura
    expect(mover(cheia, { zoom: 2, y: 0 })).toMatchObject({ zoom: 2, y: 0.25 });
    expect(mover(cheia, { zoom: 9 }).zoom).toBe(2);
    // Afastar de novo, perto da borda, traz a janela para dentro do quadro.
    expect(mover(mover(cheia, { zoom: 2, x: 0 }), { zoom: 1 }).x).toBeCloseTo(0.3164 / 2, 3);
  });

  it("só vai para o servidor o que mudou de verdade", () => {
    const c = cena();
    expect(paraMandar(c, { tela: "", janelas: [cheia] })).toBeNull();
    expect(paraMandar(c, { tela: "", janelas: [mover(cheia, { x: 0.3 })] })).toEqual({ numero: 1, tela: "", janelas: [{ x: 0.3, y: 0.5, zoom: 1 }] });
    expect(paraMandar(c, trocarTela(c, "inteiro", FORMA))).toEqual({ numero: 1, tela: "inteiro", janelas: [] });
  });

  it("de duas pessoas para a tela cheia, a janela começa na de cima", () => {
    const dupla = cena({ tela: "dupla", janelas: [{ ...cheia, x: 0.25, altura: 0.5 }, { ...cheia, x: 0.75, topo: 0.5, altura: 0.5 }] });
    const nova = trocarTela(dupla, "cheio", FORMA);
    expect(nova.janelas).toHaveLength(1);
    expect(nova.janelas[0]).toMatchObject({ x: 0.25, y: 0.5, zoom: 1, topo: 0, altura: 1 });
    expect(trocarTela(dupla, "", FORMA)).toEqual({ tela: "", janelas: dupla.janelas });
  });
});
