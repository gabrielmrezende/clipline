import type { CSSProperties } from "react";
import type { Medidas } from "../api";

const EM_PE = 9 / 16;

/** Largura dividida pela altura do vídeo pronto. Sem as medidas, o vídeo em pé de sempre. */
export const proporcaoDe = (m?: Medidas | null): number => (m?.largura && m.altura ? m.largura / m.altura : EM_PE);

export const estaEmPe = (m?: Medidas | null): boolean => Math.abs(proporcaoDe(m) - EM_PE) < 0.01;

/** Só as medidas, para mandar junto com outra coisa. */
export const medidasDe = (m?: Medidas | null): Medidas =>
  m?.largura && m.altura ? { formato: m.formato, largura: m.largura, altura: m.altura } : {};

/**
 * O que um elemento recebe para tudo dentro dele seguir a proporção do corte: `--proporcao` (largura / altura) e
 * `--escala`, quanto a largura cresce para a miniatura ocupar a mesma área da de um vídeo em pé. No 9:16 não vem nada: o
 * CSS já tem esse valor.
 */
export function moldura(m?: Medidas | null): { style?: CSSProperties; "data-formato"?: string } {
  if (!m?.largura || !m.altura || estaEmPe(m)) return {};
  return {
    style: { "--proporcao": `${m.largura} / ${m.altura}`, "--escala": Math.sqrt(proporcaoDe(m) / EM_PE).toFixed(4) } as CSSProperties,
    "data-formato": m.formato ?? "outro",
  };
}
