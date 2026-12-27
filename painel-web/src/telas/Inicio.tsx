import "./inicio.css";
import { FormEvent, Suspense, lazy, useEffect, useId, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  EpisodioDaTela,
  Inicio as DadosInicio,
  VideoLido,
  consultarVideo,
  pedirCortes,
  relogio,
} from "../api";
import { Andando, ESPERA_ANDANDO_MS, trabalhos, useInicio } from "../componentes/Andando";
import { Capa } from "../componentes/Capa";
import { EscolhaDeFormato } from "../componentes/EscolhaDeFormato";
import { EsqueletoEpisodios } from "../componentes/Esqueleto";
import { Fita } from "../componentes/Fita";
import { ParaVer, esperando } from "../componentes/ParaVer";
import { ChamarProgramar } from "../componentes/ChamarProgramar";
import { FotosEsperando } from "../componentes/FotosEsperando";
import { ParaCriar, TiposDeVideo } from "../estudio/ParaCriar";
import { useEstiloDosCortes } from "../estudio/useEstiloDosCortes";
import { frase } from "../frase";
import { gravarFotos, lerFotos } from "../preferencias";
import { textos } from "../textos";

const UltimosVideos = lazy(() => import("../estudio/UltimosVideos").then((m) => ({ default: m.UltimosVideos })));

const LIMITE_DO_ASSUNTO = 200; // letras, o mesmo do servidor
export { ESPERA_ANDANDO_MS, trabalhos };

function Pedir({ dados, aoPedir }: { dados: DadosInicio | null; aoPedir: () => void }) {
  const t = textos().pedir;
  const id = useId();
  const [link, setLink] = useState("");
  const [quantos, setQuantos] = useState("");
  const [sobre, setSobre] = useState("");
  const [fotos, setFotos] = useState(lerFotos);
  const [formato, setFormato] = useState(""); // vazio: o do canal
  const [lido, setLido] = useState<(VideoLido & { alvo: string }) | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const campo = useRef<HTMLInputElement>(null);
  const pergunta = useRef<HTMLDivElement>(null);
  const daCriar = useEstiloDosCortes();
  const escolhido = daCriar.skill !== null;

  // Quem veio da página Criar já escolheu o estilo: falta só o vídeo.
  useEffect(() => {
    if (escolhido) campo.current?.focus();
  }, [escolhido]);
  // O estilo pronto sugere quantos cortes; a pessoa ainda pode trocar.
  useEffect(() => {
    if (daCriar.preset) setQuantos(daCriar.quantos ? String(daCriar.quantos) : "");
  }, [daCriar.preset, daCriar.quantos]);
  const contas = [...new Set([3, 5, 8, 10, ...(daCriar.quantos ? [daCriar.quantos] : [])])].sort((a, b) => a - b);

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
      await pedirCortes(alvo, quantos ? Number(quantos) : null, direito, fotos, sobre.trim(), daCriar.estilo, formato);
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
    if (link.trim() && !ocupado && !daCriar.lendo) void enviar(link.trim(), false);
  }

  const videos = dados?.videos ?? [];
  const fila = dados ? esperando(dados.episodios) : [];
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
              <button type="submit" className="pedir-botao" disabled={ocupado || daCriar.lendo}>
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
            {dados?.formatos?.length ? (
              <EscolhaDeFormato
                formatos={dados.formatos}
                escolhido={formato || dados.formato_do_canal || ""}
                doCanal={dados.formato_do_canal ?? ""}
                aoEscolher={(f) => setFormato(f === dados.formato_do_canal ? "" : f)}
              />
            ) : null}
            <div className="pedir-opcoes">
              {daCriar.skill ? (
                <label>
                  {t.estilo}
                  <select value={daCriar.preset} onChange={(e) => daCriar.escolher(e.target.value)}>
                    {daCriar.skill.opcoes.map((o) => (
                      <option key={o.id} value={o.id}>
                        {o.nome}
                      </option>
                    ))}
                    <option value="">{t.estiloDoCanal}</option>
                  </select>
                </label>
              ) : null}
              <label>
                {t.quantos}
                <select value={quantos} onChange={(e) => setQuantos(e.target.value)}>
                  <option value="">{t.livre}</option>
                  {contas.map((n) => (
                    <option key={n} value={n}>
                      {t.ate(n)}
                    </option>
                  ))}
                </select>
              </label>
              {videos.length > 0 ? (
                <label>
                  {t.pasta}
                  <select value="" disabled={ocupado || daCriar.lendo} onChange={(e) => void enviar(e.target.value, false)}>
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
          {erro ?? daCriar.erro}
        </p>
        {fila.length > 0 ? <ParaCriar /> : null}
        </div>
        {/* Do lado fica o próximo passo: um corte que espera a pessoa ou, sem nenhum, o que dá para criar. */}
        {fila.length > 0 ? <ParaVer fila={fila} /> : <TiposDeVideo esperar={!dados} />}
      </div>
    </section>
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
  const criados = dados ? (
    <Suspense fallback={null}>
      <UltimosVideos />
    </Suspense>
  ) : null;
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
        {dados?.episodios.length === 0 ? criados : null}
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
        {dados?.episodios.length ? criados : null}
      </div>
    </main>
  );
}
