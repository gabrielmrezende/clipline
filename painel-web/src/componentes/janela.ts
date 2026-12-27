import type { CenaDoCorte, JanelaDoQuadro, MudancaDeCena } from "../api";

export const ZOOM_MAXIMO = 2; // o limite da montagem: mais perto que isso, a imagem fica borrada
const EM_PE = 9 / 16;

export interface Retangulo {
  esquerda: number;
  topo: number;
  largura: number;
  altura: number;
}

/** O pedaço do quadro original que a janela mostra, em frações dele. A conta é a mesma da montagem. */
export function tamanho(j: JanelaDoQuadro): { largura: number; altura: number } {
  const altura = Math.min(1 / j.zoom, 1);
  const largura = altura * j.proporcao;
  return largura <= 1 ? { largura, altura } : { largura: 1, altura: altura / largura };
}

export function retangulo(j: JanelaDoQuadro): Retangulo {
  const { largura, altura } = tamanho(j);
  return { esquerda: j.x - largura / 2, topo: j.y - altura / 2, largura, altura };
}

const entre = (valor: number, minimo: number, maximo: number) => Math.min(Math.max(valor, minimo), maximo);
const quatroCasas = (n: number) => Math.round(n * 10000) / 10000;

/** A janela com o centro ou o zoom novos, sem passar da borda do quadro. `perto`: o maior zoom, que passa de 2 numa cena
 * de chamada, que já nasceu mais perto. */
export function mover(
  j: JanelaDoQuadro, para: Partial<Pick<JanelaDoQuadro, "x" | "y" | "zoom">>, perto = Math.max(ZOOM_MAXIMO, j.zoom),
): JanelaDoQuadro {
  const nova = { ...j, ...para };
  nova.zoom = entre(nova.zoom, 1, perto);
  const { largura, altura } = tamanho(nova);
  return { ...nova, x: quatroCasas(entre(nova.x, largura / 2, 1 - largura / 2)), y: quatroCasas(entre(nova.y, altura / 2, 1 - altura / 2)) };
}

/** O que a pessoa mudou numa cena, ainda sem montar. */
export interface CenaMudada {
  tela: "cheio" | "inteiro" | "";
  janelas: JanelaDoQuadro[];
}

/** A cena em outra disposição: a pessoa ocupando a tela, ou a imagem toda. `proporcao`: a do vídeo pronto. */
export function trocarTela(cena: CenaDoCorte, tela: CenaMudada["tela"], forma: number, proporcao = EM_PE): CenaMudada {
  if (tela === "") return { tela, janelas: cena.janelas };
  if (tela === "inteiro") return { tela, janelas: [] };
  const { x, y } = cena.janelas[0] ?? { x: 0.5, y: 0.5 };
  return { tela, janelas: [mover({ x, y, zoom: 1, proporcao: proporcao / forma, topo: 0, altura: 1 }, {})] };
}

const igual = (a: JanelaDoQuadro, b: JanelaDoQuadro) =>
  Math.abs(a.x - b.x) < 0.002 && Math.abs(a.y - b.y) < 0.002 && Math.abs(a.zoom - b.zoom) < 0.005;

/** A mudança para mandar ao servidor; null quando a cena voltou a ser o que era. */
export function paraMandar(cena: CenaDoCorte, mudada: CenaMudada): MudancaDeCena | null {
  if (mudada.tela === "" && mudada.janelas.every((j, i) => igual(j, cena.janelas[i]))) return null;
  return { numero: cena.numero, tela: mudada.tela, janelas: mudada.janelas.map(({ x, y, zoom }) => ({ x, y, zoom })) };
}
