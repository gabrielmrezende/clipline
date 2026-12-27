import "./traduzirLegenda.css";
import { FormEvent, useCallback, useEffect, useId, useState } from "react";
import { Pedido, Traducoes, lerTraducoes, listarTarefas, pedirTraducao, urlDaTraducao } from "../api";
import { frase } from "../frase";
import { abreFrase, doServidor } from "../servidor";
import { lerIdioma, textos } from "../textos";
import { useAcompanharPedido } from "../useTarefas";

const ANDA = ["na fila", "montando"];

/** "en" vira "inglês" ou "English", no idioma do painel. */
function nomeDoIdioma(codigo: string): string {
  try {
    return new Intl.DisplayNames([lerIdioma()], { type: "language" }).of(codigo) ?? codigo;
  } catch {
    return codigo;
  }
}

interface Props {
  ep: string;
  /** Sem ele, todos os cortes do episódio que já têm vídeo. */
  n?: string;
  /** Muda quando o corte é refeito: o que está traduzido é lido de novo. */
  sinal?: number;
  ocupado?: boolean;
}

/** A legenda em outro idioma, num .srt e, se a pessoa marcar, num segundo vídeo. O corte de sempre não muda. */
export function TraduzirLegenda({ ep, n, sinal = 0, ocupado = false }: Props) {
  const t = textos().traduzir;
  const id = useId();
  const [aberto, setAberto] = useState(false);
  const [dados, setDados] = useState<Traducoes | null>(null);
  const [para, setPara] = useState("");
  const [video, setVideo] = useState(false);
  const [pedido, setPedido] = useState<Pedido | null>(null);
  const [final, setFinal] = useState<Pedido | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  const ler = useCallback(() => lerTraducoes(ep, n).then(setDados), [ep, n]);
  useEffect(() => {
    if (!aberto) return;
    ler().catch((x) => setErro(frase(x)));
  }, [aberto, ler, sinal]);

  // Uma tradução que já estava andando (outra aba, ou a página recarregada) continua sendo mostrada.
  useEffect(() => {
    let vivo = true;
    listarTarefas()
      .then((lista) => {
        const andando = lista.find(
          (p) => p.tipo === "traduzir" && p.episodio === ep && ANDA.includes(p.estado) && (n === undefined || (p.cortes ?? []).includes(Number(n))),
        );
        if (!vivo || !andando) return;
        setPedido(andando);
        setAberto(true);
      })
      .catch(() => {
        /* sem a lista, a tela só não mostra o andamento */
      });
    return () => {
      vivo = false;
    };
  }, [ep, n]);

  const terminar = useCallback(
    (fim: Pedido) => {
      setPedido(null);
      setFinal(fim);
      ler().catch((x) => setErro(frase(x)));
    },
    [ler],
  );
  useAcompanharPedido(pedido, setPedido, terminar, () => setErro(t.perdido));

  const escolhido = para || (dados?.idiomas.includes("en") ? "en" : (dados?.idiomas[0] ?? ""));

  async function enviar(e: FormEvent) {
    e.preventDefault();
    if (enviando || pedido || !escolhido) return;
    setErro(null);
    setFinal(null);
    setEnviando(true);
    try {
      setPedido(await pedirTraducao(ep, n, escolhido, video));
    } catch (x) {
      setErro(frase(x));
    } finally {
      setEnviando(false);
    }
  }

  const traduzidos = dados?.cortes.filter((c) => c.prontas.length > 0) ?? [];
  return (
    <section className="traduzir" aria-label={t.chamar}>
      <button type="button" aria-expanded={aberto} aria-controls={`${id}-corpo`} onClick={() => setAberto((a) => !a)}>
        {aberto ? t.fechar : t.chamar}
      </button>
      {aberto ? (
        <div id={`${id}-corpo`} className="traduzir-corpo">
          <p className="traduzir-nota">{t.texto}</p>
          {!dados ? (
            erro ? null : <p className="traduzir-nota">{t.carregando}</p>
          ) : dados.cortes.length === 0 ? (
            <p>{t.semCorte}</p>
          ) : pedido ? null : (
            <form onSubmit={enviar}>
              <label className="traduzir-para">
                {t.para}
                <select value={escolhido} onChange={(e) => setPara(e.target.value)}>
                  {dados.idiomas.map((i) => (
                    <option key={i} value={i}>
                      {nomeDoIdioma(i)}
                    </option>
                  ))}
                </select>
              </label>
              <label className="traduzir-opcao">
                <input type="checkbox" checked={video} onChange={(e) => setVideo(e.target.checked)} />
                <span>
                  {t.video} <small>{t.videoTexto}</small>
                </span>
              </label>
              <button type="submit" disabled={enviando || ocupado}>
                {enviando ? t.enviando : t.enviar(dados.cortes.length)}
              </button>
            </form>
          )}
          <div role="status">
            {pedido ? (
              <div className="andamento ativo">
                <p>{pedido.estado === "na fila" ? t.naFila : pedido.progresso ? doServidor(pedido.progresso) : t.traduzindo}</p>
              </div>
            ) : final ? (
              <p className={final.estado === "pronto" ? undefined : "mensagem-erro"}>{final.estado === "pronto" ? t.feito : t.falhou}</p>
            ) : null}
          </div>
          {final && !pedido ? <Conferir final={final} /> : null}
          {erro ? (
            <p role="alert" className="mensagem-erro">
              {erro}
            </p>
          ) : null}
          {traduzidos.length > 0 && !pedido ? (
            <>
              <h3>{t.prontas}</h3>
              <ul className="traduzir-prontas">
                {traduzidos.map((c) => (
                  <li key={c.numero}>
                    {n === undefined ? (
                      <p>
                        {c.numero}. {c.titulo}
                      </p>
                    ) : null}
                    {c.prontas.map((p) => (
                      <div key={p.idioma} className="traduzir-idioma">
                        <span>{nomeDoIdioma(p.idioma)}</span>
                        <a href={urlDaTraducao(ep, c.numero, p.idioma, "srt")} download aria-label={t.baixar(t.srt, nomeDoIdioma(p.idioma), c.titulo)}>
                          {t.srt}
                        </a>
                        {p.video ? (
                          <a href={urlDaTraducao(ep, c.numero, p.idioma, "mp4")} download aria-label={t.baixar(t.mp4, nomeDoIdioma(p.idioma), c.titulo)}>
                            {t.mp4}
                          </a>
                        ) : null}
                        {p.antiga ? <small>{t.antiga}</small> : null}
                      </div>
                    ))}
                  </li>
                ))}
              </ul>
            </>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}

/** O que o programa avisou: as frases para conferir, ou o motivo de não ter dado certo. */
function Conferir({ final }: { final: Pedido }) {
  const t = textos().traduzir;
  const linhas = [...(final.estado === "pronto" ? [] : final.mensagem.split("\n")), ...final.avisos].filter(Boolean);
  if (linhas.length === 0) return null;
  return (
    <>
      {final.estado === "pronto" ? <h3>{t.conferir}</h3> : null}
      <ul className="traduzir-avisos">
        {linhas.map((a) => (
          <li key={a}>{abreFrase(a)}</li>
        ))}
      </ul>
    </>
  );
}
