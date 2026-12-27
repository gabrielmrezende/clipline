import "./verCorte.css";
import { FormEvent, ReactNode, useCallback, useEffect, useId, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import {
  Conferencia,
  CorteDetalhe,
  EpisodioDaTela,
  Pedido,
  Post,
  aprovarCorte,
  caminhoCorte,
  lerConferencia,
  lerInicio,
  listarTarefas,
  montarCorte,
  mudarFrases,
  pedir,
  reenquadrar,
  refazerCorte,
  relogio,
  urlDaCapa,
  urlDoPacote,
} from "../api";
import { gravarAvancado, lerAvancado } from "../avancado";
import { AparenciaDoCorte } from "../componentes/AparenciaDoCorte";
import { CapaDoCorte } from "../componentes/CapaDoCorte";
import { ChamarProgramar } from "../componentes/ChamarProgramar";
import { useConfirmar } from "../componentes/Confirmacao";
import { CorrecoesDaLegenda } from "../componentes/CorrecoesDaLegenda";
import { EditorPost } from "../componentes/EditorPost";
import { EnquadramentoDoCorte } from "../componentes/EnquadramentoDoCorte";
import { EsqueletoLinhas } from "../componentes/Esqueleto";
import { Fita } from "../componentes/Fita";
import { FotosDoCorte } from "../componentes/FotosDoCorte";
import { FotosEsperando } from "../componentes/FotosEsperando";
import { FrasesDoCorte } from "../componentes/FrasesDoCorte";
import { esperando } from "../componentes/ParaVer";
import { medidasDe, moldura } from "../componentes/formato";
import { TraduzirLegenda } from "../componentes/TraduzirLegenda";
import { copiarTexto } from "../copiar";
import { frase } from "../frase";
import { abreFrase, doServidor } from "../servidor";
import { numero, textos } from "../textos";
import { abrirCorte, lerPrevia } from "../transicao";
import { useAcompanharPedido } from "../useTarefas";
import { Corte } from "./Corte";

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
          copiarTexto(texto)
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
  const [episodio, setEpisodio] = useState<EpisodioDaTela | null>(null);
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
  const previa = lerPrevia(useLocation().state);
  const navegar = useNavigate();
  const confirmar = useConfirmar();
  const video = useRef<HTMLVideoElement>(null);
  const campo = useRef<HTMLTextAreaElement>(null);

  const ler = useCallback(async () => {
    try {
      const [corte, inicio] = await Promise.all([
        pedir<CorteDetalhe>(caminhoCorte(ep, n)),
        lerInicio().catch(() => null), // sem o episódio, a tela só perde a fita e os vizinhos
      ]);
      setDados(corte);
      setEpisodio(inicio?.episodios.find((e) => e.nome === ep) ?? null);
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
  if (!dados) {
    // Já com a capa e o título que a pessoa tocou: nada pula de lugar quando os dados chegam.
    return (
      <main className="ver" aria-busy="true" {...moldura(previa)}>
        <div className="ver-palco">
          <div className="ver-quadro">{previa?.capa ? <img src={previa.capa} alt="" /> : null}</div>
        </div>
        <div className="ver-folha">
          <div className="ver-onde">{voltar}</div>
          {previa ? <h1>{previa.titulo}</h1> : null}
          <EsqueletoLinhas rotulo={t.carregando} linhas={5} />
        </div>
      </main>
    );
  }

  const { bloco, aprovacao } = dados;
  const irmaos = episodio?.cortes ?? [];
  const posicao = irmaos.findIndex((c) => c.numero === bloco.numero);
  const [anterior, seguinte] = [irmaos[posicao - 1], irmaos[posicao + 1]];
  // Depois de aprovar: o próximo que ainda espera, mesmo que esteja antes deste na fita.
  const fila = (episodio ? esperando([episodio]) : []).map((e) => e.corte).filter((c) => c.numero !== bloco.numero);
  const proximo = fila.find((c) => c.numero > bloco.numero) ?? fila[0];
  const refazendo = pedido !== null;
  const ocupado = enviando || refazendo;
  const temVideo = !(bloco.erro && bloco.video_final.length === 0);
  const meuVideo = bloco.video_final.find((v) => v !== "corte-aprovado.mp4");
  const aprovado = aprovacao?.estado === "aprovado" || Boolean(meuVideo);
  const este = irmaos[posicao] as (typeof irmaos)[number] | undefined;
  const revisar = este?.estado === "revisar" && !aprovado;
  const motivo = este?.motivo ?? "";
  const comConserto = (mensagem: string, conserto?: string) =>
    conserto ? `${abreFrase(mensagem)}. ${t.oQueFazer(conserto)}` : abreFrase(mensagem);
  const achados = (conferencia?.itens ?? []).filter((i) => i.mensagem !== motivo); // o motivo já abre a lista
  const base = caminhoCorte(ep, n);
  const arquivo = meuVideo ? `${base}/video-final/${encodeURIComponent(meuVideo)}` : `${base}/video?v=${versao}`;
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

  /** Manda o corte ser montado de novo. Num corte aprovado, só depois de a pessoa confirmar. */
  async function refazer(enviar: () => Promise<Pedido>) {
    if (aprovado && !(await confirmar(t.mudarAprovado))) return;
    setErroAcao(null);
    setFinal(null);
    setAcabouDeAprovar(false);
    setEnviando(true);
    // No Windows, um arquivo aberto no player não pode ser trocado.
    video.current?.pause?.();
    try {
      setPedido(await enviar());
    } catch (x) {
      setErroAcao(frase(x));
    } finally {
      setEnviando(false);
    }
  }

  function enviarTexto(e: FormEvent) {
    e.preventDefault();
    if (texto.trim()) void refazer(() => refazerCorte(ep, n, { texto }));
  }

  let quadro: ReactNode;
  if (refazendo) {
    quadro = (
      <p role="status" className="ver-quadro-texto">
        <strong>{t.refazendo}</strong>
        {pedido.progresso ? <span>{doServidor(pedido.progresso)}</span> : null}
      </p>
    );
  } else if (!temVideo) {
    quadro = (
      <p className="ver-quadro-texto">
        <strong>{t.semVideo}</strong>
        {bloco.erro ? <span>{doServidor(bloco.erro)}</span> : null}
      </p>
    );
  } else {
    quadro = (
      <video
        key={versao}
        ref={video}
        src={arquivo}
        poster={previa?.capa ?? urlDaCapa(ep, n, versao)}
        controls
        playsInline
        preload="metadata"
        aria-label={bloco.titulo}
      />
    );
  }

  return (
    <main className="ver" {...moldura(dados)}>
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
        {episodio && posicao >= 0 ? (
          <Fita duracao={episodio.duracao} cortes={irmaos} aceso={bloco.numero} fina />
        ) : null}
        <h1>{bloco.titulo}</h1>

        {final && !refazendo ? (
          <div role="status" className={final.estado === "pronto" ? "ver-feito" : "mensagem-erro"}>
            <p>{final.estado === "pronto" ? t.refeito : t.falhou}</p>
            {final.estado === "pronto" ? final.avisos.filter((a) => /^(Tirei|Voltou)/.test(a)).map((a) => <p key={a}>{doServidor(a)}</p>) : null}
            {final.estado !== "pronto" && final.mensagem ? <p>{abreFrase(final.mensagem)}</p> : null}
          </div>
        ) : null}

        {(revisar || achados.length > 0) && !aprovado && !refazendo ? (
          <section className="ver-olhar" aria-labelledby={`${id}-olhar`} data-revisar={revisar || undefined}>
            <h2 id={`${id}-olhar`}>{revisar ? t.revisar : t.olhar}</h2>
            {revisar ? <p>{motivo ? comConserto(motivo, conferencia?.itens.find((i) => i.mensagem === motivo)?.conserto) : t.revisarSemMotivo}</p> : null}
            <ul>
              {achados.map((i, k) => (
                <li key={k} data-grave={i.grave || undefined}>
                  {i.grave ? comConserto(i.mensagem, i.conserto) : abreFrase(i.mensagem)}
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

        {!aprovado && !refazendo ? (
          <FotosEsperando ep={ep} quantas={episodio?.fotos_esperando ?? 0} depois={<Link to="/">{textos().fotos.acompanhar}</Link>} />
        ) : null}

        <div className="ver-acoes">
          {aprovado ? (
            <p className={acabouDeAprovar ? "ver-aprovado carimbo" : "ver-aprovado"}>{t.aprovado}</p>
          ) : (
            <button
              type="button"
              className="primario"
              disabled={ocupado || !aprovacao || aprovacao.estado === "bloqueado" || dados.montagem_desatualizada}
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
            {proximo ? (
              <Link
                to={endereco(proximo.numero)}
                onClick={(e) =>
                  abrirCorte(e, navegar, endereco(proximo.numero), {
                    capa: urlDaCapa(ep, proximo.numero, proximo.video!),
                    titulo: proximo.titulo,
                    ...medidasDe(proximo),
                  })
                }
              >
                <span className="ver-seguir-capa" data-quadro {...moldura(proximo)}>
                  <img src={urlDaCapa(ep, proximo.numero, proximo.video!)} alt="" />
                </span>
                <span>
                  <span className="ver-seguir-rotulo">{t.proximo}</span> {proximo.titulo}
                </span>
              </Link>
            ) : (
              t.acabou
            )}
          </p>
        ) : null}
        {acabouDeAprovar && aprovado && !proximo && episodio ? <ChamarProgramar episodio={episodio} /> : null}
        {!aprovado ? (
          <p className="ver-suave">
            {dados.montagem_desatualizada ? t.imagens : aprovacao?.estado === "aprovar de novo" ? t.mudou : t.naoPublica}
          </p>
        ) : null}
        {erroAcao ? (
          <p role="alert" className="mensagem-erro">
            {erroAcao}
          </p>
        ) : null}

        {temVideo && !refazendo ? (
          <div className="ver-levar">
            <a className="ver-baixar" href={arquivo} download={nomeDoArquivo(bloco.numero, bloco.titulo)}>
              {t.baixar}
            </a>
            <a className="ver-baixar" href={urlDoPacote(ep, n, versao)} download aria-describedby={`${id}-pacote`}>
              {t.pacote}
            </a>
            <p id={`${id}-pacote`} className="ver-suave">
              {t.pacoteTexto}
            </p>
          </div>
        ) : null}

        {temVideo && !refazendo ? <TraduzirLegenda ep={ep} n={n} sinal={sinal} ocupado={ocupado} /> : null}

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
                <button key={botao} type="button" disabled={enviando} onClick={() => void refazer(() => refazerCorte(ep, n, { botao }))}>
                  {rotulo}
                </button>
              ))}
            </div>
          </form>
        ) : null}

        {temVideo && !meuVideo ? (
          <div className="ajustes">
            <FrasesDoCorte ep={ep} n={n} sinal={sinal} ocupado={ocupado} aoOuvir={irPara} aoMudar={(corpo) => void refazer(() => mudarFrases(ep, n, corpo))} />
            <AparenciaDoCorte ep={ep} n={n} sinal={sinal} ocupado={ocupado} aoMontar={(botoes) => void refazer(() => refazerCorte(ep, n, { botoes }))} />
            <EnquadramentoDoCorte ep={ep} n={n} sinal={sinal} ocupado={ocupado} aoMontar={(lida, cenas) => void refazer(() => reenquadrar(ep, n, lida, cenas))} />
            <FotosDoCorte ep={ep} n={n} sinal={sinal} ocupado={ocupado} aoMudar={() => void ler()} aoMontar={() => void refazer(() => montarCorte(ep, n))} />
          </div>
        ) : null}

        {este?.porque ? (
          <section className="ver-porque" aria-labelledby={`${id}-porque`}>
            <h2 id={`${id}-porque`}>{t.porque}</h2>
            <p>{este.porque}</p>
            {este.nota != null ? <p className="ver-suave">{t.nota(numero(este.nota))}</p> : null}
          </section>
        ) : null}
        <CorrecoesDaLegenda correcoes={dados.correcoes ?? []} aoOuvir={temVideo && !refazendo ? irPara : undefined} />

        {temVideo ? <CapaDoCorte ep={ep} n={n} sinal={sinal} ocupado={ocupado} /> : null}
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

/** O nome que o vídeo ganha no celular ou no computador: "02 Por que ela mudou.mp4". */
export const nomeDoArquivo = (n: number, titulo: string) =>
  `${String(n).padStart(2, "0")} ${titulo.replace(/[\\/:*?"<>|\p{Cc}]/gu, "").trim().slice(0, 80)}.mp4`;

function Seta({ direita = false }: { direita?: boolean }) {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.25" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
      <path d={direita ? "M9 5l7 7-7 7" : "M15 5l-7 7 7 7"} />
    </svg>
  );
}
