import { MouseEvent } from "react";
import { flushSync } from "react-dom";
import { NavigateFunction } from "react-router-dom";
import type { Medidas } from "./api";

/** O que a tela do corte já mostra enquanto os dados não chegam: a capa, a proporção dela e o título que a pessoa acabou de tocar. */
export interface Previa extends Medidas {
  capa: string | null;
  titulo: string;
}

const NOME = "quadro-do-corte"; // o mesmo view-transition-name do .ver-quadro

/** Abre o corte com a capa virando o vídeo. Sem suporte do navegador, ou com movimento reduzido, só troca de tela. */
export function abrirCorte(e: MouseEvent<HTMLAnchorElement>, navegar: NavigateFunction, para: string, previa: Previa) {
  if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  e.preventDefault();
  const ir = () => {
    navegar(para, { state: previa });
    window.scrollTo?.(0, 0);
  };
  const quadro = e.currentTarget.querySelector<HTMLElement>("[data-quadro]");
  const semMovimento = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  // Pelo teclado (detail 0) a troca é direta: quem repete a ação muitas vezes não espera animação.
  if (!document.startViewTransition || !quadro || semMovimento || e.detail === 0) return ir();
  quadro.style.viewTransitionName = NOME;
  document.startViewTransition(() => flushSync(ir));
}

export function lerPrevia(estado: unknown): Previa | null {
  const p = estado as Previa | null;
  return p && typeof p === "object" && typeof p.titulo === "string" ? p : null;
}
