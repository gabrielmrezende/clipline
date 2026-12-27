import "./andando.css";
import { useCallback, useEffect, useState } from "react";
import { EpisodioDaTela, Inicio as DadosInicio, PedidoFazer, continuarEpisodio, lerInicio, pararFazer, pedirCortes } from "../api";
import { frase } from "../frase";
import { doServidor } from "../servidor";
import { textos } from "../textos";

export const ANDANDO = ["na fila", "fazendo", "parando"];
export const ESPERA_ANDANDO_MS = 2000;
export const ESPERA_PARADO_MS = 20000; // um corte feito pelo terminal também aparece

/** A tela inicial lida de novo enquanto há trabalho andando, e ao voltar para a aba. */
export function useInicio() {
  const [dados, setDados] = useState<DadosInicio | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [vez, setVez] = useState(0);
  const ler = useCallback(() => setVez((v) => v + 1), []);

  useEffect(() => {
    let vivo = true;
    let espera: ReturnType<typeof setTimeout> | undefined;
    lerInicio()
      .then((novo) => {
        if (!vivo) return;
        setDados(novo);
        setErro(null);
        const andando =
          novo.pedidos.some((p) => ANDANDO.includes(p.estado)) ||
          novo.episodios.some((e) => e.andamento?.vivo || e.cortes.some((c) => c.estado === "fazendo"));
        espera = setTimeout(ler, andando ? ESPERA_ANDANDO_MS : ESPERA_PARADO_MS);
      })
      .catch((x) => {
        if (!vivo) return;
        setErro(frase(x));
        espera = setTimeout(ler, ESPERA_PARADO_MS);
      });
    return () => {
      vivo = false;
      if (espera) clearTimeout(espera);
    };
  }, [vez, ler]);

  useEffect(() => {
    const aoVoltar = () => document.visibilityState === "visible" && ler();
    document.addEventListener("visibilitychange", aoVoltar);
    return () => document.removeEventListener("visibilitychange", aoVoltar);
  }, [ler]);

  return { dados, erro, ler };
}

/** Um trabalho que ainda não é um episódio pronto: na fila, andando, parado ou com erro. */
export interface Trabalho {
  chave: string;
  titulo: string;
  estado: string;
  passo: string;
  mensagem: string;
  pedido: PedidoFazer | null;
  episodio: EpisodioDaTela | null;
}

export function trabalhos(dados: DadosInicio): Trabalho[] {
  const lista: Trabalho[] = [];
  const vistos = new Set<string>();
  for (const p of [...dados.pedidos].reverse()) {
    if (p.estado === "pronto") continue;
    const episodio =
      dados.episodios.find((e) => e.nome === p.episodio) ?? dados.episodios.find((e) => e.andamento?.pedido === p.id) ?? null;
    // Um pedido antigo que parou não fala pelo episódio que outro processo (ou o terminal) já levou adiante.
    if (episodio && !ANDANDO.includes(p.estado) && (episodio.andamento?.vivo || episodio.andamento?.estado === "pronto")) continue;
    if (episodio) vistos.add(episodio.nome);
    const andando = p.estado === "fazendo" && episodio?.andamento?.vivo ? episodio.andamento : null;
    lista.push({
      chave: p.id,
      titulo: episodio?.nome ?? p.titulo,
      estado: p.estado,
      passo: andando?.passo ?? (p.estado === "fazendo" && p.mensagem ? "video" : ""),
      mensagem: andando?.mensagem ?? p.mensagem,
      pedido: p,
      episodio,
    });
  }
  for (const e of dados.episodios) {
    if (vistos.has(e.nome) || !e.andamento || e.andamento.estado === "pronto") continue;
    lista.push({ chave: e.nome, titulo: e.nome, estado: e.andamento.estado, passo: e.andamento.passo,
      mensagem: e.andamento.mensagem, pedido: null, episodio: e });
  }
  return lista;
}

/** De "Montar os vídeos: corte 2 de 6" fica "2/6"; de "Pegar o vídeo: 42%", "42%". */
function detalhe(mensagem: string): string {
  const [, corte, total, parte] = /: (?:corte (\d+) de (\d+)|(\d+%))$/.exec(mensagem) ?? [];
  return parte ?? (corte ? `${corte}/${total}` : "");
}

export function Andando({ trabalho, passos, aoMudar }: { trabalho: Trabalho; passos: string[]; aoMudar: () => void }) {
  const t = textos().fazendo;
  const [erro, setErro] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const { estado, pedido, episodio } = trabalho;
  const posicao = passos.indexOf(trabalho.passo);
  const andando = estado === "fazendo" || estado === "parando";

  async function clicar(acao: () => Promise<unknown>) {
    setOcupado(true);
    setErro(null);
    try {
      await acao();
      aoMudar();
    } catch (x) {
      setErro(frase(x));
    } finally {
      setOcupado(false);
    }
  }

  const continuar = episodio
    ? () => continuarEpisodio(episodio.nome)
    : pedido
      ? () => pedirCortes(pedido.alvo, pedido.quantos, true, pedido.fotos, pedido.sobre ?? "", pedido.estilo)
      : null;

  return (
    <li className="trabalho" data-estado={estado}>
      <div className="trabalho-cabeca">
        <h3>{trabalho.titulo}</h3>
        {pedido && (andando || estado === "na fila") ? (
          <button type="button" className="discreto" disabled={ocupado || estado === "parando"} onClick={() => void clicar(() => pararFazer(pedido.id))}>
            {estado === "parando" ? t.parando : estado === "na fila" ? t.tirar : t.parar}
          </button>
        ) : null}
      </div>
      {andando ? (
        <>
          <ol className="passos" aria-hidden="true">
            {passos.map((p, i) => (
              <li key={p} data-feito={i < posicao || undefined} data-agora={i === posicao || undefined} />
            ))}
          </ol>
          <p role="status">
            {t.passos[trabalho.passo] ?? t.comecando} <span className="trabalho-detalhe">{detalhe(trabalho.mensagem)}</span>
          </p>
          <p className="trabalho-nota">
            {posicao >= 0 ? `${t.passo(posicao + 1, passos.length)}. ` : ""}
            {t.fechar}
          </p>
        </>
      ) : estado === "na fila" ? (
        <p>{t.filaTexto}</p>
      ) : (
        <>
          <p className={estado === "interrompido" || estado === "esperando" ? undefined : "trabalho-motivo"}>
            {estado === "interrompido" ? `${t.parou}. ${t.parouTexto}` : estado === "esperando" ? t.esperando : doServidor(trabalho.mensagem)}
          </p>
          <div className="trabalho-acoes">
            {continuar ? (
              <button type="button" disabled={ocupado} onClick={() => void clicar(continuar)}>
                {t.continuar}
              </button>
            ) : null}
            {pedido ? (
              <button type="button" className="discreto" disabled={ocupado} onClick={() => void clicar(() => pararFazer(pedido.id))}>
                {t.tirar}
              </button>
            ) : null}
          </div>
        </>
      )}
      {erro ? (
        <p role="alert" className="mensagem-erro">
          {erro}
        </p>
      ) : null}
    </li>
  );
}
