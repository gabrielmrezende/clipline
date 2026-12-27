import "./inicio.css";
import { FormEvent, useCallback, useEffect, useId, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  EpisodioDaTela,
  Inicio as DadosInicio,
  PedidoFazer,
  VideoLido,
  consultarVideo,
  continuarEpisodio,
  lerInicio,
  pararFazer,
  pedirCortes,
  relogio,
} from "../api";
import { Capa } from "../componentes/Capa";
import { EsqueletoEpisodios } from "../componentes/Esqueleto";
import { Fita } from "../componentes/Fita";
import { ParaVer, esperando } from "../componentes/ParaVer";
import { ChamarProgramar } from "../componentes/ChamarProgramar";
import { FotosEsperando } from "../componentes/FotosEsperando";
import { ParaCriar } from "../estudio/ParaCriar";
import { frase } from "../frase";
import { gravarFotos, lerFotos } from "../preferencias";
import { doServidor } from "../servidor";
import { textos } from "../textos";

const ANDANDO = ["na fila", "fazendo", "parando"];
const LIMITE_DO_ASSUNTO = 200; // letras, o mesmo do servidor
export const ESPERA_ANDANDO_MS = 2000;
export const ESPERA_PARADO_MS = 20000; // um corte feito pelo terminal também aparece

/** A tela inicial lida de novo enquanto há trabalho andando, e ao voltar para a aba. */
function useInicio() {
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

function Pedir({ dados, aoPedir }: { dados: DadosInicio | null; aoPedir: () => void }) {
  const t = textos().pedir;
  const id = useId();
  const [link, setLink] = useState("");
  const [quantos, setQuantos] = useState("");
  const [sobre, setSobre] = useState("");
  const [fotos, setFotos] = useState(lerFotos);
  const [lido, setLido] = useState<(VideoLido & { alvo: string }) | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const campo = useRef<HTMLInputElement>(null);
  const pergunta = useRef<HTMLDivElement>(null);

  // A pergunta sobre o vídeo recebe o foco: quem usa teclado ou leitor de tela não fica no botão que sumiu.
  useEffect(() => {
    if (lido) pergunta.current?.focus();
  }, [lido]);

  async function enviar(alvo: string, direito: boolean) {
    setOcupado(true);
    setErro(null);
    try {
      if (!direito) {
        const video = await consultarVideo(alvo);
        if (!video.autorizado) {
          setLido({ ...video, alvo });
          return;
        }
      }
      await pedirCortes(alvo, quantos ? Number(quantos) : null, direito, fotos, sobre.trim());
      setLido(null);
      setLink("");
      setSobre("");
      aoPedir();
    } catch (x) {
      setErro(frase(x));
    } finally {
      setOcupado(false);
    }
  }

  function aoEnviar(e: FormEvent) {
    e.preventDefault();
    if (link.trim() && !ocupado) void enviar(link.trim(), false);
  }

  const videos = dados?.videos ?? [];
  return (
    <section className="pedir" aria-labelledby={`${id}-titulo`}>
      <div className="pedir-dentro">
        <div className="pedir-principal">
        <h1 id={`${id}-titulo`}>{t.titulo}</h1>
        <p className="pedir-sub">{t.sub}</p>
        {dados && !dados.pode_fazer ? (
          <p className="pedir-nota">{t.outraPasta}</p>
        ) : lido ? (
          <div className="pedir-pergunta" ref={pergunta} tabIndex={-1} role="group" aria-labelledby={`${id}-video`}>
            <h2 id={`${id}-video`}>
              {lido.titulo} {lido.duracao ? <span>{relogio(lido.duracao)}</span> : null}
            </h2>
            <p>
              {lido.canal ? t.canal(lido.canal) : t.semCanal} {t.direito}
            </p>
            <div className="pedir-acoes">
              <button type="button" className="pedir-botao" disabled={ocupado} onClick={() => void enviar(lido.alvo, true)}>
                {t.meu}
              </button>
              <button
                type="button"
                className="pedir-secundario"
                disabled={ocupado}
                onClick={() => {
                  setLido(null);
                  setErro(null);
                  requestAnimationFrame(() => campo.current?.focus());
                }}
              >
                {t.naoMeu}
              </button>
            </div>
            {lido.canal_id ? (
              <p className="pedir-lembrar">
                {t.lembrar} <code>{`[automatico]\ncanais = ["${lido.canal_id}"]`}</code>
              </p>
            ) : null}
          </div>
        ) : (
          <form onSubmit={aoEnviar}>
            <label className="so-leitor" htmlFor={`${id}-link`}>
              {t.link}
            </label>
            <div className="pedir-linha">
              <input
                ref={campo}
                id={`${id}-link`}
                type="url"
                inputMode="url"
                autoComplete="off"
                placeholder={t.exemplo}
                value={link}
                required
                onChange={(e) => setLink(e.target.value)}
              />
              <button type="submit" className="pedir-botao" disabled={ocupado}>
                {ocupado ? t.olhando : t.fazer}
              </button>
            </div>
            <label className="pedir-sobre">
              {t.sobre}
              <input
                type="text"
                autoComplete="off"
                maxLength={LIMITE_DO_ASSUNTO}
                placeholder={t.sobreExemplo}
                value={sobre}
                onChange={(e) => setSobre(e.target.value)}
              />
              <small>{t.sobreTexto}</small>
            </label>
            <div className="pedir-opcoes">
              <label>
                {t.quantos}
                <select value={quantos} onChange={(e) => setQuantos(e.target.value)}>
                  <option value="">{t.livre}</option>
                  {[3, 5, 8, 10].map((n) => (
                    <option key={n} value={n}>
                      {t.ate(n)}
                    </option>
                  ))}
                </select>
              </label>
              {videos.length > 0 ? (
                <label>
                  {t.pasta}
                  <select value="" disabled={ocupado} onChange={(e) => void enviar(e.target.value, false)}>
                    <option value="">{t.escolha}</option>
                    {videos.map((v) => (
                      <option key={v} value={v}>
                        {v.split(/[\\/]/).pop()}
                      </option>
                    ))}
                  </select>
                </label>
              ) : null}
            </div>
            <label className="pedir-fotos">
              <input
                type="checkbox"
                checked={fotos}
                onChange={(e) => {
                  setFotos(e.target.checked);
                  gravarFotos(e.target.checked);
                }}
              />
              <span>
                {t.fotos} <small>{t.fotosTexto}</small>
              </span>
            </label>
          </form>
        )}
        <p role="alert" className="pedir-erro">
          {erro}
        </p>
        <ParaCriar />
        </div>
        {dados ? <ParaVer fila={esperando(dados.episodios)} /> : null}
      </div>
    </section>
  );
}

/** Um trabalho que ainda não é um episódio pronto: na fila, andando, parado ou com erro. */
interface Trabalho {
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

function Andando({ trabalho, passos, aoMudar }: { trabalho: Trabalho; passos: string[]; aoMudar: () => void }) {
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
      ? () => pedirCortes(pedido.alvo, pedido.quantos, true, pedido.fotos, pedido.sobre ?? "")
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

function Episodio({ episodio, aoMudar }: { episodio: EpisodioDaTela; aoMudar: () => void }) {
  const t = textos().episodios;
  const [aceso, setAceso] = useState<number | null>(null);
  const conta = (estado: string) => episodio.cortes.filter((c) => c.estado === estado).length;
  const resumo = [
    conta("para ver") ? t.ver(conta("para ver")) : "",
    conta("revisar") ? t.revisar(conta("revisar")) : "",
    conta("aprovado") ? t.aprovados(conta("aprovado")) : "",
    conta("erro") ? t.erros(conta("erro")) : "",
  ].filter(Boolean);
  return (
    <li className="rolo">
      <div className="rolo-cabeca">
        <h3>
          <Link to={`/episodios/${encodeURIComponent(episodio.nome)}`}>{episodio.nome}</Link>
        </h3>
        <p>{episodio.aviso ?? (resumo.join(", ") || t.semCortes)}</p>
      </div>
      {episodio.sem_assunto?.length ? <p className="rolo-nota">{t.semAssunto(episodio.sem_assunto)}</p> : null}
      <FotosEsperando ep={episodio.nome} quantas={episodio.fotos_esperando} aoPedir={aoMudar} />
      <ChamarProgramar episodio={episodio} />
      {episodio.cortes.length > 0 ? (
        <>
          <Fita duracao={episodio.duracao} cortes={episodio.cortes} aceso={aceso} />
          <ul className="capas">
            {episodio.cortes.map((c) => (
              <li key={c.numero}>
                <Capa ep={episodio.nome} corte={c} aoApontar={setAceso} />
              </li>
            ))}
          </ul>
        </>
      ) : null}
    </li>
  );
}

const EXEMPLO = [
  [420, 500],
  [1130, 1205],
  [1890, 2000],
  [2660, 2720],
  [3480, 3590],
  [4700, 4770],
].map(([inicio, fim], i) => ({ numero: i + 1, titulo: "", inicio, fim, data: "", estado: "para ver" as const, video: null, nota: null, porque: "" }));

// A fita acende os cortes, da esquerda para a direita, só na primeira vez que o painel abre: é uma apresentação, não um
// efeito de toda visita.
let jaAcendeu = false;

export function Inicio() {
  const { dados, erro, ler } = useInicio();
  const [estreia] = useState(!jaAcendeu);
  const t = textos();
  const carregou = dados !== null;
  useEffect(() => {
    if (!carregou) return;
    jaAcendeu = true;
    // O pedaço da tela do corte já vem no cache: a capa vira o vídeo sem esperar a rede.
    void import("./VerCorte").catch(() => {});
  }, [carregou]);
  const andando = dados ? trabalhos(dados) : [];
  return (
    <main className="inicio" data-estreia={estreia || undefined}>
      <Pedir dados={dados} aoPedir={ler} />
      <div className="inicio-corpo">
        {erro ? (
          <p role="alert" className="mensagem-erro">
            {erro}
          </p>
        ) : null}
        {andando.length > 0 ? (
          <section aria-labelledby="titulo-fazendo">
            <h2 id="titulo-fazendo">{t.fazendo.titulo}</h2>
            <ul className="trabalhos">
              {andando.map((a) => (
                <Andando key={a.chave} trabalho={a} passos={dados!.passos} aoMudar={ler} />
              ))}
            </ul>
          </section>
        ) : null}
        <section aria-labelledby="titulo-episodios">
          <h2 id="titulo-episodios">{t.episodios.titulo}</h2>
          {!dados && !erro ? <EsqueletoEpisodios /> : null}
          {dados && dados.episodios.length === 0 ? (
            <div className="inicio-vazio">
              <Fita duracao={5400} cortes={EXEMPLO} />
              <p>{t.episodios.vazio}</p>
            </div>
          ) : null}
          <ul className="rolos">
            {dados?.episodios.map((e) => <Episodio key={e.nome} episodio={e} aoMudar={ler} />)}
          </ul>
        </section>
      </div>
    </main>
  );
}
