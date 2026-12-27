import "./verCorte.css";
import { FormEvent, ReactNode, useCallback, useEffect, useId, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  Bloco,
  Conferencia,
  CorteDetalhe,
  EpisodioDetalhe,
  Pedido,
  Post,
  aprovarCorte,
  caminhoCorte,
  caminhoEpisodio,
  lerConferencia,
  listarTarefas,
  pedir,
  refazerCorte,
  relogio,
  urlDaCapa,
} from "../api";
import { gravarAvancado, lerAvancado } from "../avancado";
import { EditorPost } from "../componentes/EditorPost";
import { EsqueletoCorte } from "../componentes/Esqueleto";
import { textos } from "../textos";
import { useAcompanharPedido } from "../useTarefas";
import { Corte } from "./Corte";
import { frase } from "./Inicio";

const REFAZEM = ["musica", "montar", "trecho", "refazer"];
const ANDA = ["na fila", "montando"];
const REDES = [
  { id: "tiktok", nome: "TikTok" },
  { id: "youtube", nome: "YouTube" },
  { id: "instagram", nome: "Instagram" },
] as const;

/** A tela do corte: a simples, ou a de blocos para quem ligou a edição avançada. */
export function VerCorte() {
  const { ep = "", n = "" } = useParams();
  const [avancada, setAvancada] = useState(lerAvancado);
  function trocar(ligada: boolean) {
    gravarAvancado(ligada);
    setAvancada(ligada);
    window.scrollTo?.(0, 0);
  }
  if (!avancada) return <CorteSimples key={`${ep}/${n}`} ep={ep} n={n} aoAvancar={() => trocar(true)} />;
  return (
    <>
      <p className="faixa-avancada">
        <span>{textos().corte.avancada}</span>
        <button type="button" className="discreto" onClick={() => trocar(false)}>
          {textos().corte.simples}
        </button>
      </p>
      <Corte />
    </>
  );
}

function Copiar({ texto }: { texto: string }) {
  const t = textos().corte;
  const [estado, setEstado] = useState<"" | "copiado" | "falhou">("");
  useEffect(() => setEstado(""), [texto]);
  return (
    <>
      <button
        type="button"
        onClick={() => {
          Promise.resolve()
            .then(() => navigator.clipboard.writeText(texto))
            .then(() => setEstado("copiado"))
            .catch(() => setEstado("falhou"));
        }}
      >
        {estado === "copiado" ? t.copiado : t.copiar}
      </button>
      <span role="status" className={estado === "falhou" ? "suave" : "so-leitor"}>
        {estado === "copiado" ? t.copiado : estado === "falhou" ? t.naoCopiou : ""}
      </span>
    </>
  );
}

function TextosDoPost({ ep, n, sinal }: { ep: string; n: string; sinal: number }) {
  const t = textos().corte;
  const [post, setPost] = useState<Post | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [rede, setRede] = useState<(typeof REDES)[number]["id"]>("tiktok");
  const [editando, setEditando] = useState(false);

  useEffect(() => {
    if (editando) return;
    let vivo = true;
    pedir<Post>(`${caminhoCorte(ep, n)}/post`)
      .then((p) => vivo && (setPost(p), setErro(p.campos ? null : t.semTextos)))
      .catch(() => vivo && setErro(t.semTextos));
    return () => {
      vivo = false;
    };
  }, [ep, n, sinal, editando, t.semTextos]);

  const campos = post?.campos;
  const redes = REDES.filter((r) => !post?.redes || post.redes.includes(r.id));
  const atual = redes.find((r) => r.id === rede)?.id ?? redes[0]?.id;
  const texto = campos && atual ? (atual === "youtube" ? campos.youtube_descricao : campos[atual]) : "";
  return (
    <section aria-labelledby="titulo-textos" className="ver-textos">
      <div className="ver-textos-cabeca">
        <h2 id="titulo-textos">{t.textos}</h2>
        {campos ? (
          <button type="button" className="discreto" onClick={() => setEditando((e) => !e)}>
            {editando ? t.lerTextos : t.editar}
          </button>
        ) : null}
      </div>
      {editando ? (
        <EditorPost ep={ep} n={n} recarregarSinal={sinal} />
      ) : erro ? (
        <p className="ver-suave">{erro}</p>
      ) : campos ? (
        <>
          <div className="ver-redes" role="group" aria-label={t.textos}>
            {redes.map((r) => (
              <button key={r.id} type="button" aria-pressed={r.id === atual} onClick={() => setRede(r.id)}>
                {r.nome}
              </button>
            ))}
          </div>
          {atual === "youtube" ? (
            <div className="ver-texto">
              <p>
                <strong>{campos.youtube_titulo}</strong>
              </p>
              <Copiar texto={campos.youtube_titulo} />
            </div>
          ) : null}
          <div className="ver-texto">
            <p>{texto}</p>
            <Copiar texto={texto} />
          </div>
        </>
      ) : null}
    </section>
  );
}

function CorteSimples({ ep, n, aoAvancar }: { ep: string; n: string; aoAvancar: () => void }) {
  const t = textos().corte;
  const id = useId();
  const [dados, setDados] = useState<CorteDetalhe | null>(null);
  const [irmaos, setIrmaos] = useState<Bloco[]>([]);
  const [conferencia, setConferencia] = useState<Conferencia | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [versao, setVersao] = useState(() => String(Date.now()));
  const [sinal, setSinal] = useState(0);
  const [pedido, setPedido] = useState<Pedido | null>(null);
  const [final, setFinal] = useState<Pedido | null>(null);
  const [abrirRefazer, setAbrirRefazer] = useState(false);
  const [texto, setTexto] = useState("");
  const [enviando, setEnviando] = useState(false);
  const [acabouDeAprovar, setAcabouDeAprovar] = useState(false);
  const [erroAcao, setErroAcao] = useState<string | null>(null);
  const video = useRef<HTMLVideoElement>(null);
  const campo = useRef<HTMLTextAreaElement>(null);

  const ler = useCallback(async () => {
    try {
      const [corte, episodio] = await Promise.all([
        pedir<CorteDetalhe>(caminhoCorte(ep, n)),
        pedir<EpisodioDetalhe>(caminhoEpisodio(ep)),
      ]);
      setDados(corte);
      setIrmaos(episodio.cortes);
      setErro(null);
    } catch (x) {
      setErro(frase(x));
    }
    lerConferencia(ep, n).then(setConferencia).catch(() => setConferencia(null));
  }, [ep, n]);

  useEffect(() => {
    void ler();
    // Um pedido que já estava andando (outra aba, ou a página recarregada) continua sendo mostrado.
    listarTarefas()
      .then((lista) => {
        const andando = lista.find(
          (p) => p.episodio === ep && REFAZEM.includes(p.tipo ?? "musica") && (p.cortes ?? [p.numero]).includes(Number(n)) && ANDA.includes(p.estado),
        );
        if (andando) setPedido(andando);
      })
      .catch(() => {
        /* sem a lista, a tela só não mostra o andamento */
      });
  }, [ler, ep, n]);

  const terminar = useCallback(
    (fim: Pedido | null) => {
      setPedido(null);
      setFinal(fim);
      setVersao(String(Date.now()));
      setSinal((s) => s + 1);
      if (fim?.estado === "pronto") {
        setTexto("");
        setAbrirRefazer(false);
      }
      void ler();
    },
    [ler],
  );
  useAcompanharPedido(pedido, setPedido, terminar, () => terminar(null));

  const voltar = (
    <Link to={`/episodios/${encodeURIComponent(ep)}`} className="alvo-inline">
      {ep}
    </Link>
  );
  if (erro && !dados) {
    return (
      <main className="coluna">
        {voltar}
        <p role="alert" className="mensagem-erro">
          {erro}
        </p>
      </main>
    );
  }
  if (!dados) return <EsqueletoCorte voltar={voltar} />;

  const { bloco, aprovacao } = dados;
  const posicao = irmaos.findIndex((c) => c.numero === bloco.numero);
  const [anterior, seguinte] = [irmaos[posicao - 1], irmaos[posicao + 1]];
  const refazendo = pedido !== null;
  const temVideo = !(bloco.erro && bloco.video_final.length === 0);
  const meuVideo = bloco.video_final.find((v) => v !== "corte-aprovado.mp4");
  const aprovado = aprovacao?.estado === "aprovado" || Boolean(meuVideo);
  const base = caminhoCorte(ep, n);
  const endereco = (numero: number) => `/episodios/${encodeURIComponent(ep)}/cortes/${numero}`;

  function irPara(segundos: number) {
    if (!video.current) return;
    video.current.currentTime = Math.max(0, segundos - 0.5);
    video.current.play?.()?.catch?.(() => {});
    video.current.focus();
  }

  async function aprovar() {
    setErroAcao(null);
    setEnviando(true);
    try {
      await aprovarCorte(ep, n);
      setAcabouDeAprovar(true);
      setFinal(null);
      await ler();
    } catch (x) {
      setErroAcao(frase(x));
    } finally {
      setEnviando(false);
    }
  }

  async function refazer(oQue: { botao: string } | { texto: string }) {
    setErroAcao(null);
    setFinal(null);
    setAcabouDeAprovar(false);
    setEnviando(true);
    // No Windows, um arquivo aberto no player não pode ser trocado.
    video.current?.pause?.();
    try {
      setPedido(await refazerCorte(ep, n, oQue));
    } catch (x) {
      setErroAcao(frase(x));
    } finally {
      setEnviando(false);
    }
  }

  function enviarTexto(e: FormEvent) {
    e.preventDefault();
    if (texto.trim()) void refazer({ texto });
  }

  let quadro: ReactNode;
  if (refazendo) {
    quadro = (
      <p role="status" className="ver-quadro-texto">
        <strong>{t.refazendo}</strong>
        {pedido.progresso ? <span>{pedido.progresso}</span> : null}
      </p>
    );
  } else if (!temVideo) {
    quadro = (
      <p className="ver-quadro-texto">
        <strong>{t.semVideo}</strong>
        {bloco.erro ? <span>{bloco.erro}</span> : null}
      </p>
    );
  } else {
    quadro = (
      <video
        key={versao}
        ref={video}
        src={meuVideo ? `${base}/video-final/${encodeURIComponent(meuVideo)}` : `${base}/video?v=${versao}`}
        poster={urlDaCapa(ep, n, versao)}
        controls
        playsInline
        preload="metadata"
        aria-label={bloco.titulo}
      />
    );
  }

  return (
    <main className="ver">
      <div className="ver-palco">
        <div className="ver-quadro">{quadro}</div>
      </div>
      <div className="ver-folha">
        <nav className="ver-onde" aria-label={posicao >= 0 ? t.posicao(posicao + 1, irmaos.length) : ep}>
          {voltar}
          {posicao >= 0 ? (
            <span className="ver-ordem">
              {anterior ? (
                <Link to={endereco(anterior.numero)} aria-label={`${t.anterior}: ${anterior.titulo}`}>
                  <Seta />
                </Link>
              ) : null}
              <span>{t.posicao(posicao + 1, irmaos.length)}</span>
              {seguinte ? (
                <Link to={endereco(seguinte.numero)} aria-label={`${t.seguinte}: ${seguinte.titulo}`}>
                  <Seta direita />
                </Link>
              ) : null}
            </span>
          ) : null}
        </nav>
        <h1>{bloco.titulo}</h1>

        {final && !refazendo ? (
          <div role="status" className={final.estado === "pronto" ? "ver-feito" : "mensagem-erro"}>
            <p>{final.estado === "pronto" ? t.refeito : t.falhou}</p>
            {final.estado !== "pronto" && final.mensagem ? <p>{final.mensagem}</p> : null}
          </div>
        ) : null}

        {conferencia && conferencia.itens.length > 0 && !aprovado && !refazendo ? (
          <section className="ver-olhar" aria-labelledby={`${id}-olhar`}>
            <h2 id={`${id}-olhar`}>{t.olhar}</h2>
            <ul>
              {conferencia.itens.map((i, k) => (
                <li key={k} data-grave={i.grave || undefined}>
                  {i.mensagem}
                  {i.em !== null ? (
                    <button type="button" className="discreto" aria-label={t.irPara(relogio(i.em))} onClick={() => irPara(i.em!)}>
                      {relogio(i.em)}
                    </button>
                  ) : null}
                </li>
              ))}
            </ul>
          </section>
        ) : null}

        <div className="ver-acoes">
          {aprovado ? (
            <p className={acabouDeAprovar ? "ver-aprovado carimbo" : "ver-aprovado"}>{t.aprovado}</p>
          ) : (
            <button
              type="button"
              className="primario"
              disabled={enviando || refazendo || !aprovacao || aprovacao.estado === "bloqueado" || dados.montagem_desatualizada}
              onClick={() => void aprovar()}
            >
              {aprovacao?.estado === "aprovar de novo" ? t.denovo : t.aprovar}
            </button>
          )}
          <button
            type="button"
            aria-expanded={abrirRefazer}
            aria-controls={`${id}-refazer`}
            disabled={refazendo || !temVideo || Boolean(meuVideo)}
            onClick={() => {
              setAbrirRefazer((a) => !a);
              if (!abrirRefazer) requestAnimationFrame(() => campo.current?.focus());
            }}
          >
            {abrirRefazer ? t.fechar : t.refazer}
          </button>
        </div>
        {acabouDeAprovar && aprovado ? (
          <p className="ver-seguir" role="status">
            {seguinte ? (
              <Link to={endereco(seguinte.numero)}>
                {t.proximo} {seguinte.titulo}
              </Link>
            ) : (
              t.acabou
            )}
          </p>
        ) : !aprovado ? (
          <p className="ver-suave">
            {dados.montagem_desatualizada ? t.imagens : aprovacao?.estado === "aprovar de novo" ? t.mudou : t.naoPublica}
          </p>
        ) : null}
        {erroAcao ? (
          <p role="alert" className="mensagem-erro">
            {erroAcao}
          </p>
        ) : null}

        {abrirRefazer && !refazendo ? (
          <form id={`${id}-refazer`} className="ver-refazer" onSubmit={enviarTexto}>
            <label htmlFor={`${id}-pedido`}>{t.pergunta}</label>
            <textarea
              ref={campo}
              id={`${id}-pedido`}
              rows={3}
              maxLength={2000}
              placeholder={t.exemplo}
              value={texto}
              onChange={(e) => setTexto(e.target.value)}
            />
            <button type="submit" disabled={enviando || !texto.trim()}>
              {t.enviar}
            </button>
            <p id={`${id}-prontos`}>{t.prontos}</p>
            <div className="ver-prontos" role="group" aria-labelledby={`${id}-prontos`}>
              {Object.entries(t.botoes).map(([botao, rotulo]) => (
                <button key={botao} type="button" disabled={enviando} onClick={() => void refazer({ botao })}>
                  {rotulo}
                </button>
              ))}
            </div>
          </form>
        ) : null}

        <TextosDoPost ep={ep} n={n} sinal={sinal} />

        <section className="ver-avancada">
          <button type="button" onClick={aoAvancar}>
            {t.avancada}
          </button>
          <p className="ver-suave">{t.avancadaTexto}</p>
        </section>
      </div>
    </main>
  );
}

function Seta({ direita = false }: { direita?: boolean }) {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.25" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
      <path d={direita ? "M9 5l7 7-7 7" : "M15 5l-7 7 7 7"} />
    </svg>
  );
}
