import { KeyboardEvent, useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import {
  Bloco,
  Calendario as DadosCalendario,
  EpisodioDetalhe,
  caminhoEpisodio,
  pedir,
} from "../api";
import { Calendario } from "../componentes/Calendario";
import { EsqueletoCartoes, EsqueletoLinhas } from "../componentes/Esqueleto";
import { ImagensDoEpisodio } from "../componentes/ImagensDoEpisodio";
import { MaisCortes } from "../componentes/MaisCortes";
import { Markdown } from "../componentes/Markdown";
import { mensagem } from "../componentes/imagensComum";
import { Selo } from "../componentes/Selo";
import { TraduzirLegenda } from "../componentes/TraduzirLegenda";
import { NOMES } from "../motivos";
import { quandoCurto } from "../quando";
import { doServidor } from "../servidor";
import { textos } from "../textos";

const ABAS = ["cortes", "calendario", "imagens", "descartados"] as const;
type AbaId = (typeof ABAS)[number];

function Erro({ texto }: { texto: string }) {
  return (
    <p role="alert" className="mensagem-erro">
      {texto}
    </p>
  );
}

function Cortes({ ep, cortes }: { ep: string; cortes: Bloco[] }) {
  const t = textos().episodio;
  if (cortes.length === 0) return <p>{t.nenhum}</p>;
  return (
    <ul className="cartoes grade">
      {cortes.map((c) => (
        <li key={c.numero} className="cartao">
          <Link to={`/episodios/${encodeURIComponent(ep)}/cortes/${c.numero}`} className="alvo">
            <h3 className="corte-titulo">
              <span className="corte-num">{c.numero}.</span> {c.titulo}
            </h3>
            <p>{c.montando ? <span className="suave">{t.montando}</span> : <Selo valor={c.selo} />}</p>
            <p>{c.data ? t.publica(quandoCurto(c.data)) : t.semData}</p>
            <p className="redes">{c.redes.map((r) => NOMES[r] ?? r).join(", ")}</p>
          </Link>
        </li>
      ))}
    </ul>
  );
}

function PainelCalendario({ ep }: { ep: string }) {
  const [dados, setDados] = useState<DadosCalendario | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  useEffect(() => {
    pedir<DadosCalendario>(`${caminhoEpisodio(ep)}/calendario`)
      .then(setDados)
      .catch((x) => setErro(mensagem(x)));
  }, [ep]);
  if (erro) return <Erro texto={erro} />;
  if (!dados) return <EsqueletoLinhas rotulo={textos().episodio.carregandoCalendario} linhas={4} />;
  return <Calendario itens={dados.itens} />;
}

function PainelDescartados({ ep }: { ep: string }) {
  const [texto, setTexto] = useState<string | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  useEffect(() => {
    pedir<{ texto: string }>(`${caminhoEpisodio(ep)}/descartados`)
      .then((d) => setTexto(d.texto))
      .catch((x) => setErro(mensagem(x)));
  }, [ep]);
  if (erro) return <Erro texto={erro} />;
  if (texto === null) return <EsqueletoLinhas rotulo={textos().episodio.carregandoDescartados} />;
  if (!texto.trim()) return <p>{textos().episodio.nenhumDescartado}</p>;
  return <Markdown texto={texto} />;
}

export function Episodio() {
  const t = textos().episodio;
  const { ep = "" } = useParams();
  const [params, setParams] = useSearchParams();
  const aba: AbaId = ABAS.find((a) => a === params.get("aba")) ?? "cortes";
  const [detalhe, setDetalhe] = useState<EpisodioDetalhe | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const lista = useRef<HTMLDivElement>(null);
  const [indicador, setIndicador] = useState<{ x: number; w: number } | null>(null);

  // A linha azul embaixo da aba escolhida desliza até a nova aba.
  useLayoutEffect(() => {
    function medir() {
      const ativa = lista.current?.querySelector<HTMLElement>('[aria-selected="true"]');
      if (!ativa || !lista.current) return;
      setIndicador({ x: ativa.offsetLeft, w: ativa.offsetWidth });
      const { scrollLeft, clientWidth } = lista.current;
      const fim = ativa.offsetLeft + ativa.offsetWidth;
      if (ativa.offsetLeft < scrollLeft || fim > scrollLeft + clientWidth) lista.current.scrollLeft = fim - clientWidth;
    }
    medir();
    window.addEventListener("resize", medir);
    void document.fonts?.ready.then(medir);
    return () => window.removeEventListener("resize", medir);
  }, [aba]);

  const ler = useCallback(
    () =>
      pedir<EpisodioDetalhe>(caminhoEpisodio(ep))
        .then(setDetalhe)
        .catch((x) => setErro(mensagem(x))),
    [ep],
  );
  useEffect(() => {
    setDetalhe(null);
    setErro(null);
    void ler();
  }, [ler]);

  function escolher(id: AbaId) {
    setParams(id === "cortes" ? {} : { aba: id }, { replace: true });
  }

  function teclas(e: KeyboardEvent<HTMLButtonElement>, i: number) {
    let alvo = -1;
    if (e.key === "ArrowRight") alvo = (i + 1) % ABAS.length;
    else if (e.key === "ArrowLeft") alvo = (i - 1 + ABAS.length) % ABAS.length;
    else if (e.key === "Home") alvo = 0;
    else if (e.key === "End") alvo = ABAS.length - 1;
    if (alvo < 0) return;
    e.preventDefault();
    escolher(ABAS[alvo]);
    document.getElementById(`aba-${ABAS[alvo]}`)?.focus();
  }

  return (
    <main className="coluna">
      <p className="voltar">
        <Link to="/" className="alvo-inline">
          {t.voltar}
        </Link>
      </p>
      <h1>{ep}</h1>
      {detalhe?.resumo.aviso ? <p className="aviso">⚠ {doServidor(detalhe.resumo.aviso)}</p> : null}
      <div role="tablist" aria-label={t.secoes} className="abas" ref={lista}>
        {ABAS.map((a, i) => (
          <button
            key={a}
            role="tab"
            id={`aba-${a}`}
            aria-selected={aba === a}
            aria-controls={aba === a ? `painel-${a}` : undefined}
            tabIndex={aba === a ? 0 : -1}
            onClick={() => escolher(a)}
            onKeyDown={(e) => teclas(e, i)}
          >
            {t.abas[a]}
          </button>
        ))}
        {indicador ? (
          <span
            className="abas-indicador"
            aria-hidden="true"
            style={{ transform: `translateX(${indicador.x}px) scaleX(${indicador.w})` }}
          />
        ) : null}
      </div>
      <div role="tabpanel" id={`painel-${aba}`} aria-labelledby={`aba-${aba}`}>
        {erro ? <Erro texto={erro} /> : null}
        {aba === "cortes" && !erro ? (
          detalhe ? (
            <>
              {detalhe.cortes.length > 0 ? (
                <div className="acoes-do-episodio">
                  <MaisCortes key={ep} ep={ep} montando={detalhe.cortes.some((c) => c.montando)} aoMudar={() => void ler()} />
                  <TraduzirLegenda key={`${ep}-traduzir`} ep={ep} />
                </div>
              ) : null}
              <Cortes ep={ep} cortes={detalhe.cortes} />
            </>
          ) : (
            <EsqueletoCartoes />
          )
        ) : null}
        {aba === "calendario" ? <PainelCalendario ep={ep} /> : null}
        {aba === "imagens" && !erro ? (
          detalhe ? (
            <ImagensDoEpisodio ep={ep} cortes={detalhe.cortes} />
          ) : (
            <EsqueletoLinhas rotulo={t.carregandoImagens} linhas={4} />
          )
        ) : null}
        {aba === "descartados" ? <PainelDescartados ep={ep} /> : null}
      </div>
    </main>
  );
}
