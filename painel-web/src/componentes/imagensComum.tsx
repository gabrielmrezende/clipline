import { useCallback, useRef, useState } from "react";
import { ErroApi, OrcamentoIa, Pedido, ResumoFotos, cancelarTarefa, formatarDolar, formatarMb } from "../api";
import { doServidor } from "../servidor";
import { textos } from "../textos";
import { ESPERA_CONSULTA_MS, useAcompanharPedido } from "../useTarefas";
import type { OpcoesConfirmacao } from "./Confirmacao";

export const PEDIDO_PERDIDO = textos().imagens.perdido;

export const ativo = (p: Pedido | null) => p !== null && (p.estado === "na fila" || p.estado === "montando");
export const ehDeImagens = (p: Pedido) => p.tipo === "fotos" || p.tipo === "ia" || p.tipo === "montar";
export const NADA_PARA_REFAZER = textos().imagens.nadaPendente;

/**
 * Entre os pedidos de um bloco (os mais recentes primeiro): o que ainda anda ou, se o último foi interrompido pelo
 * fechamento do painel, ele (para tentar de novo ou descartar). Pronto, erro e cancelado ficam para trás.
 */
export function paraRetomar(pedidos: Pedido[]): Pedido | undefined {
  return pedidos.find(ativo) ?? (pedidos[0]?.estado === "interrompido" ? pedidos[0] : undefined);
}

export function mensagem(x: unknown): string {
  return x instanceof ErroApi ? doServidor(x.detail) : textos().imagens.inesperado;
}

/** Confirmação de baixar fotos; `substituidas` diz o que acontece com as fotos de antes. */
export function confirmacaoDeFotos(r: ResumoFotos, substituidas: string): OpcoesConfirmacao {
  const t = textos().imagens;
  return {
    titulo: t.perguntaFotos(t.fotos(r.fotos), formatarMb(r.megabytes), r.origem),
    resumo: substituidas,
    itens: r.avisos,
    confirmar: t.baixar,
  };
}

/** Confirmação de gerar imagens de IA: gasta dinheiro, então o custo vai em destaque. */
export function confirmacaoDeIa(o: OrcamentoIa): OpcoesConfirmacao {
  const t = textos().imagens;
  return {
    titulo: t.perguntaIa(t.imagens(o.imagens), o.provedor, o.modelo, formatarDolar(o.custo_usd)),
    custo: formatarDolar(o.custo_usd),
    confirmar: t.gerar,
  };
}

export function rotuloDeFotos(r: ResumoFotos | null): string {
  const t = textos().imagens;
  return r ? `${t.baixarEscolhidas} (${t.fotos(r.fotos)}, ${formatarMb(r.megabytes)})` : t.baixarEscolhidas;
}

export function rotuloDeIa(o: OrcamentoIa | null): string {
  const t = textos().imagens;
  return o ? `${t.gerarAprovadas} (${t.imagens(o.imagens)}, ${formatarDolar(o.custo_usd)})` : t.gerarAprovadas;
}

/**
 * Uma ação de cada vez (ler o resumo ou o orçamento, confirmar, enviar): enquanto ela não termina,
 * novos cliques são ignorados, então um clique duplo abre uma confirmação só.
 */
export function useUmaPorVez(): [boolean, (acao: () => Promise<void>) => Promise<void>] {
  const [ocupado, setOcupado] = useState(false);
  const emCurso = useRef(false);
  const rodar = useCallback(async (acao: () => Promise<void>) => {
    if (emCurso.current) return;
    emCurso.current = true;
    setOcupado(true);
    try {
      await acao();
    } finally {
      emCurso.current = false;
      setOcupado(false);
    }
  }, []);
  return [ocupado, rodar];
}

/** Por que um corte não tem fotos para baixar (escolha vazia, IA sem prompt…), logo abaixo dos botões. */
export function AvisosDoResumo({ resumo }: { resumo: ResumoFotos | null }) {
  if (!resumo || resumo.avisos.length === 0) return null;
  return (
    <ul className="alertas" aria-label={textos().imagens.avisos}>
      {resumo.avisos.map((a, i) => (
        <li key={i} className="aviso">
          ⚠ {doServidor(a)}
        </li>
      ))}
    </ul>
  );
}

/** Uma mensagem de erro (ou aviso) em destaque; nada quando vazia. */
export function Alerta({ texto }: { texto: string | null | undefined }) {
  return texto ? (
    <p role="alert" className="mensagem-erro">
      {texto}
    </p>
  ) : null;
}

/**
 * Acompanha o pedido até ele terminar: pelos eventos da fila (SSE) ou, se eles falharem, consultando a cada 2 s.
 * Ao terminar chama `aoTerminar` uma vez; se o painel esqueceu o pedido (404), limpa-o e chama `aoPerder`.
 */
export const useAcompanhamento = useAcompanharPedido;

/** "cancelado antes de começar" vira "Cancelado antes de começar." */
export function frase(texto: string): string {
  if (!texto) return "";
  return `${texto[0].toUpperCase()}${texto.slice(1)}${texto.endsWith(".") ? "" : "."}`;
}

const PARA_NO_MEIO = ["ia"]; // os tipos que param no meio (antes da próxima imagem paga)

interface PropsAndamento {
  pedido: Pedido;
  /** Com ele, aparecem Cancelar o pedido (na fila), Parar (IA gerando) e Descartar o pedido (interrompido). */
  aoMudar?: (p: Pedido) => void;
  /** Refaz o pedido interrompido pelo mesmo caminho do botão original (com a mesma confirmação). */
  aoTentarDeNovo?: () => void;
}

export function AndamentoPedido({ pedido, aoMudar, aoTentarDeNovo }: PropsAndamento) {
  const t = textos().imagens;
  const [erro, setErro] = useState<string | null>(null);
  const [cancelando, setCancelando] = useState(false);
  const texto: Record<Pedido["estado"], string> = {
    "na fila": t.naFila,
    montando: pedido.cancelando
      ? t.parandoIa
      : doServidor(pedido.progresso ?? "") || t.andamento[pedido.tipo ?? ""] || t.andamento.fotos,
    pronto: t.pronto,
    erro: t.erro(doServidor(pedido.mensagem)),
    interrompido: t.interrompido(doServidor(pedido.mensagem)),
    cancelado: frase(doServidor(pedido.mensagem)),
  };
  const podeParar = pedido.estado === "montando" && PARA_NO_MEIO.includes(pedido.tipo ?? "") && !pedido.cancelando;
  const rotuloCancelar =
    pedido.estado === "na fila"
      ? t.cancelarPedido
      : pedido.estado === "interrompido"
        ? t.descartarPedido
        : t.pararIa;

  async function cancelar() {
    if (!aoMudar) return;
    setErro(null);
    setCancelando(true);
    try {
      aoMudar(await cancelarTarefa(pedido.id));
    } catch (x) {
      setErro(mensagem(x));
    } finally {
      setCancelando(false);
    }
  }

  return (
    <div className={ativo(pedido) ? "andamento ativo" : "andamento"} role="status">
      <p className={pedido.estado === "erro" ? "mensagem-erro" : undefined}>{texto[pedido.estado]}</p>
      {pedido.estado === "interrompido" && aoTentarDeNovo ? (
        <button type="button" onClick={aoTentarDeNovo}>
          {t.deNovo}
        </button>
      ) : null}
      {aoMudar && (pedido.estado === "na fila" || pedido.estado === "interrompido" || podeParar) ? (
        <button
          type="button"
          disabled={cancelando}
          title={podeParar ? t.ficam : undefined}
          onClick={() => void cancelar()}
        >
          {rotuloCancelar}
        </button>
      ) : null}
      <Alerta texto={erro} />
      {pedido.estado === "pronto" && pedido.mensagem ? <p>{doServidor(pedido.mensagem)}</p> : null}
      {pedido.avisos.length > 0 ? (
        <ul className="alertas">
          {pedido.avisos.map((a, i) => (
            <li key={i} className="aviso">
              ⚠ {doServidor(a)}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

export { ESPERA_CONSULTA_MS };
