import "./preparar.css";
import { useEffect, useId, useRef, useState } from "react";
import { frase } from "../frase";
import * as api from "./api";
import { Andamento } from "./Andamento";
import { Arquivos, BotaoDeArquivo } from "./Arquivos";
import { CampoDoAjuste } from "./CampoDoAjuste";
import { Escrita, Icone } from "./campos";
import { aceita, comAjuste, coresDosEstilos, doPapel, faltando, grupos, letraSobre, valorDe, valorDoEstilo } from "./formulario";
import { EscolhaDeVoz, eDeVoz } from "./EscolhaDeVoz";
import { formatoDeAntes, proporcao } from "./MeusVideos";
import { idiomaDoPainel, no, textosDoEstudio } from "./textos";
import type { Material, Skill } from "./tipos";
import type { Envios } from "./useEnvios";
import type { Estado } from "./useProjeto";

interface Props {
  estado: Estado;
  skill: Skill | null;
  envios: Envios;
  /** O agente que decide as propostas; "" quando não há, nulo enquanto não se sabe. */
  agente: string | null;
  /** Lê as Skills de novo: um estilo foi guardado ou tirado. */
  aoMudarEstilos: () => void;
}

/** Os arquivos, o estilo e os ajustes: tudo o que a proposta usa. */
export function Preparar({ estado, skill, envios, agente, aoMudarEstilos }: Props) {
  const t = textosDoEstudio();
  const projeto = estado.projeto!;
  const solto = useSoltar(!!skill && !estado.ocupado, (arquivos) => skill && envios.enviar(arquivos, skill.entradas, projeto.materiais));
  const faltas = skill ? faltando(skill, projeto.materiais) : [];
  const enviando = envios.envios.some((e) => e.fase !== "recusado");
  const deFora = faltas.length === 0 ? projeto.faltas : [];
  const pode = !!skill && faltas.length === 0 && deFora.length === 0 && !enviando && !estado.ocupado;
  const montar = () => void estado.fazer("previa");
  const recado = () => {
    if (estado.ocupado || enviando) return "";
    const nomes = faltas.length > 0 ? faltas.map(({ entrada }) => no(entrada.nome)) : deFora;
    if (nomes.length > 0) return `${t.preparo.falta} ${nomes.join(", ")}`;
    if (!projeto.linha) return t.preparo.tudoPronto;
    return projeto.em_dia ? "" : t.preparo.atrasada;
  };

  return (
    <div className="preparar" data-solto={solto || undefined}>
      <section className="palco" aria-label={t.arquivos.titulo}>
        <Vitrine estado={estado} skill={skill} envios={envios} />
        <Andamento estado={estado} acao={pode ? montar : undefined} />
      </section>
      <div className="lateral">
        <fieldset className="lateral-corpo" disabled={estado.ocupado}>
          <legend className="so-leitor">{t.projeto.passos.arquivos}</legend>
          {estado.ocupado ? <p className="lateral-nota">{t.preparo.trancado}</p> : null}
          {skill ? (
            <>
              {/* O estilo vem antes: é o que mais muda o vídeo, e o arquivo que falta já é pedido no monitor. */}
              <Estilos estado={estado} skill={skill} aoMudarEstilos={aoMudarEstilos} />
              <section>
                <h2>{t.arquivos.titulo}</h2>
                <Arquivos estado={estado} skill={skill} envios={envios} />
              </section>
              {skill.ajustes.filter(eDeVoz).map((a) => (
                <EscolhaDeVoz key={a.id} ajuste={a} estado={estado} skill={skill} envios={envios} />
              ))}
              <Formatos estado={estado} skill={skill} />
              <section>
                <Escrita
                  nome={t.preparo.pedido}
                  ajuda={agente === null ? undefined : agente ? t.preparo.pedidoComAgente : t.preparo.pedidoSemAgente}
                  exemplo={t.preparo.pedidoExemplo}
                  linhas={3}
                  limite={2000}
                  valor={projeto.pedido}
                  aoMudar={(pedido) => estado.preferir({ pedido })}
                />
              </section>
              <Ajustes estado={estado} skill={skill} />
              <GuardarEstilo estado={estado} aoGuardar={aoMudarEstilos} />
            </>
          ) : null}
        </fieldset>
        {skill ? (
          <div className="lateral-pe">
            <p role="status">
              {recado()}
            </p>
            <button type="button" className={projeto.linha && projeto.em_dia ? "" : "primario"} disabled={!pode} onClick={montar}>
              {projeto.linha ? t.preparo.remontar : t.preparo.montar}
            </button>
          </div>
        ) : null}
      </div>
      {solto ? (
        <div className="soltar" aria-hidden="true">
          <p>{t.arquivos.soltar}</p>
        </div>
      ) : null}
    </div>
  );
}

/** Arquivos soltos em qualquer lugar da janela. Devolve se há algo sendo arrastado agora. */
function useSoltar(ligado: boolean, aoSoltar: (arquivos: File[]) => void): boolean {
  const [dentro, setDentro] = useState(false);
  const acao = useRef(aoSoltar);
  acao.current = aoSoltar;
  useEffect(() => {
    if (!ligado) {
      setDentro(false);
      return;
    }
    let quantos = 0; // entra e sai de cada elemento por onde o arquivo passa
    const temArquivo = (e: DragEvent) => Array.from(e.dataTransfer?.types ?? []).includes("Files");
    const entrou = (e: DragEvent) => {
      if (!temArquivo(e)) return;
      quantos += 1;
      setDentro(true);
    };
    const saiu = (e: DragEvent) => {
      if (!temArquivo(e)) return;
      quantos = Math.max(0, quantos - 1);
      if (quantos === 0) setDentro(false);
    };
    const porCima = (e: DragEvent) => temArquivo(e) && e.preventDefault();
    const soltou = (e: DragEvent) => {
      if (!temArquivo(e)) return;
      e.preventDefault();
      quantos = 0;
      setDentro(false);
      const arquivos = Array.from(e.dataTransfer?.files ?? []);
      if (arquivos.length > 0) acao.current(arquivos);
    };
    window.addEventListener("dragenter", entrou);
    window.addEventListener("dragleave", saiu);
    window.addEventListener("dragover", porCima);
    window.addEventListener("drop", soltou);
    return () => {
      window.removeEventListener("dragenter", entrou);
      window.removeEventListener("dragleave", saiu);
      window.removeEventListener("dragover", porCima);
      window.removeEventListener("drop", soltou);
    };
  }, [ligado]);
  return dentro;
}

/** O que está no monitor antes de haver proposta: o arquivo principal ou, sem ele, o lugar de soltar. */
function Vitrine({ estado, skill, envios }: { estado: Estado; skill: Skill | null; envios: Envios }) {
  const t = textosDoEstudio().arquivos;
  const projeto = estado.projeto!;
  const formato = proporcao(projeto.formato);
  const [medida, setMedida] = useState<{ url: string; proporcao: number } | null>(null);
  const principal = skill?.entradas.find((e) => e.minimo > 0) ?? skill?.entradas[0];
  const mostrar: Material | undefined =
    skill?.entradas.flatMap((e) => doPapel(projeto.materiais, e.papel)).find((m) => m.tipo === "video" || m.tipo === "imagem") ??
    projeto.materiais.find((m) => m.tipo === "texto" || m.tipo === "audio");
  const indo = envios.envios.find((e) => e.fase === "enviando" || e.fase === "conferindo");
  const daMidia = mostrar && medida?.url === mostrar.url ? medida.proporcao : formato;

  if (mostrar) {
    const { url, tipo, nome, texto } = mostrar;
    const visual = tipo === "video" || tipo === "imagem";
    return (
      <div className="palco-quadro" style={{ "--proporcao": visual ? daMidia : formato } as React.CSSProperties}>
        {tipo === "video" ? (
          <video
            key={url}
            src={`${url}#t=0.1`}
            controls
            playsInline
            preload="metadata"
            aria-label={nome}
            onLoadedMetadata={(e) => {
              const { videoWidth: w, videoHeight: h } = e.currentTarget;
              if (w && h) setMedida({ url, proporcao: w / h });
            }}
          />
        ) : tipo === "imagem" ? (
          <img src={url} alt={nome} onLoad={(e) => setMedida({ url, proporcao: e.currentTarget.naturalWidth / e.currentTarget.naturalHeight })} />
        ) : tipo === "texto" ? (
          <p className="palco-texto">{texto?.trim()}</p>
        ) : (
          <div className="palco-som">
            <p>{nome}</p>
            <audio src={url} controls preload="metadata" aria-label={nome} />
          </div>
        )}
      </div>
    );
  }
  const deArquivo = principal?.tipos.filter((tipo) => tipo !== "texto") ?? [];
  return (
    <div className="palco-quadro palco-vazio" style={{ "--proporcao": formato } as React.CSSProperties}>
      {indo ? (
        <div className="palco-convite">
          <strong className="palco-parte">{Math.round(indo.parte * 100)}%</strong>
          <p>{indo.fase === "conferindo" ? t.conferindo : indo.nome}</p>
        </div>
      ) : principal && skill ? (
        <div className="palco-convite">
          {deArquivo.length > 0 ? <Icone nome="enviar" tamanho={36} /> : null}
          <strong>{deArquivo.length > 0 ? t.solte(no(principal.nome)) : no(principal.nome)}</strong>
          <p>{no(principal.ajuda)}</p>
          {deArquivo.length > 0 ? (
            <BotaoDeArquivo
              rotulo={principal.maximo > 1 ? t.escolherVarios : t.escolher}
              aceita={aceita(deArquivo)}
              varios={principal.maximo > 1}
              className="amarelo"
              desligado={estado.ocupado}
              aoEscolher={(novos) => envios.enviar(novos, skill.entradas, projeto.materiais, { papel: principal.papel })}
            />
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

/** As escolhas deste vídeo viram um estilo com nome, na lista dos prontos. */
function GuardarEstilo({ estado, aoGuardar }: { estado: Estado; aoGuardar: () => void }) {
  const t = textosDoEstudio().preparo;
  const [nome, setNome] = useState("");
  const [recado, setRecado] = useState("");
  const [ocupado, setOcupado] = useState(false);
  async function guardar() {
    setOcupado(true);
    try {
      // O nome de um estilo não pode passar na frente do último ajuste, que ainda pode estar indo.
      await estado.gravarPreferencias();
      const { id } = await api.guardarEstilo(estado.projeto!.id, nome.trim());
      estado.preferir({ preset: id, ajustes: estado.projeto!.ajustes });
      setRecado(t.guardado(nome.trim()));
      setNome("");
      aoGuardar();
    } catch (x) {
      setRecado(frase(x));
    } finally {
      setOcupado(false);
    }
  }
  return (
    <section className="guardar-estilo">
      <h2>{t.guardarEstilo}</h2>
      <p className="lateral-nota">{t.guardarEstiloTexto}</p>
      <div>
        <input aria-label={t.nomeDoEstilo} placeholder={t.nomeDoEstilo} maxLength={60} value={nome} onChange={(e) => setNome(e.target.value)} />
        <button type="button" disabled={ocupado || !nome.trim()} onClick={() => void guardar()}>
          {t.guardar}
        </button>
      </div>
      <p role="status" className="lateral-nota">
        {recado}
      </p>
    </section>
  );
}

function Estilos({ estado, skill, aoMudarEstilos }: { estado: Estado; skill: Skill; aoMudarEstilos: () => void }) {
  const t = textosDoEstudio().preparo;
  const id = useId();
  const projeto = estado.projeto!;
  const atual = projeto.preset || skill.presets[0]?.id;
  const cores = coresDosEstilos(skill);
  const [erro, setErro] = useState("");
  if (skill.presets.length === 0) return null;
  const comImagem = !!skill.retratos?.length;
  const formato = t.formatos[projeto.formato]?.[0] ?? projeto.formato;
  async function tirar(estilo: string) {
    try {
      await api.tirarEstilo(skill.id, estilo);
      setErro("");
      aoMudarEstilos();
    } catch (x) {
      setErro(frase(x));
    }
  }
  return (
    <fieldset className="estilos" data-com-imagem={comImagem || undefined}>
      <legend>{t.estilo}</legend>
      {comImagem && projeto.formato !== "9:16" ? <p className="estilo-escolhido">{t.imagensEmPe(formato, projeto.formato)}</p> : null}
      {skill.presets.map((p) => (
        <label key={p.id}>
          <input type="radio" name={id} checked={p.id === atual} onChange={() => estado.preferir({ preset: p.id })} />
          {skill.retratos?.includes(p.id) ? (
            <img className="estilo-retrato" src={api.retratoDoEstilo(skill.id, p.id, idiomaDoPainel())} alt="" width={270} height={480} loading="lazy" />
          ) : cores || comImagem ? (
            <span className="estilo-amostra" aria-hidden="true" style={cores ? { background: cores[p.id], color: letraSobre(cores[p.id]) } : undefined}>
              Aa
            </span>
          ) : null}
          <span>
            <strong>{no(p.nome)}</strong>
            {comImagem ? null : <span>{no(p.descricao)}</span>}
          </span>
          {p.id.startsWith("meu-") && p.id !== atual ? (
            <button type="button" className="so-icone estilo-tirar" aria-label={t.tirarEstilo(no(p.nome))} title={t.tirarEstilo(no(p.nome))} onClick={() => void tirar(p.id)}>
              <Icone nome="tirar" tamanho={18} />
            </button>
          ) : null}
        </label>
      ))}
      {comImagem ? <p className="estilo-escolhido">{no(skill.presets.find((p) => p.id === atual)?.descricao)}</p> : null}
      {erro ? <p role="alert">{erro}</p> : null}
    </fieldset>
  );
}

function Formatos({ estado, skill }: { estado: Estado; skill: Skill }) {
  const t = textosDoEstudio().preparo;
  const id = useId();
  const projeto = estado.projeto!;
  if (skill.formatos.length < 2) return null;
  // O formato trocado só vale quando o vídeo é montado de novo; até lá, Ajustar e Exportar mostram o de antes.
  const antes = formatoDeAntes(projeto);
  return (
    <fieldset className="formas">
      <legend>{t.formato}</legend>
      {skill.formatos.map((f) => {
        const [nome, onde] = t.formatos[f] ?? [f, ""];
        return (
          <label key={f}>
            <input type="radio" name={id} checked={f === projeto.formato} onChange={() => estado.preferir({ formato: f })} />
            <span className="forma-desenho" aria-hidden="true" style={{ "--proporcao": proporcao(f) } as React.CSSProperties} />
            <span>
              <strong>
                {nome} <small>{f}</small>
              </strong>{" "}
              <span>{onde}</span>
            </span>
          </label>
        );
      })}
      {antes ? (
        <p className="estilo-escolhido" role="status">
          {t.formatoAntes(t.formatos[antes][0], t.formatos[projeto.formato]?.[0] ?? projeto.formato)}
        </p>
      ) : null}
    </fieldset>
  );
}

function Ajustes({ estado, skill }: { estado: Estado; skill: Skill }) {
  const t = textosDoEstudio().preparo;
  const projeto = estado.projeto!;
  const { preset, ajustes } = projeto;
  const mudados = Object.keys(ajustes).filter((id) => skill.ajustes.some((a) => a.id === id));
  return (
    <section className="ajustes">
      <div className="ajustes-topo">
        <h2>{t.ajustes}</h2>
        {mudados.length > 0 ? (
          <button type="button" className="discreto" onClick={() => estado.preferir({ ajustes: {} })}>
            {t.voltarTodos}
          </button>
        ) : null}
      </div>
      <p className="lateral-nota">{t.ajustesTexto}</p>
      {grupos({ ...skill, ajustes: skill.ajustes.filter((a) => !eDeVoz(a)) }).map((grupo) => {
        const quantos = grupo.ajustes.filter((a) => mudados.includes(a.id)).length;
        return (
          <details key={grupo.id} name="ajustes-do-video">
            <summary>
              <span>{t.grupos[grupo.id] ?? grupo.id}</span>
              {quantos > 0 ? <span className="ajustes-conta">{t.mudados(quantos)}</span> : null}
            </summary>
            <div className="ajustes-corpo">
              {grupo.ajustes.map((a) => (
                <CampoDoAjuste
                  key={a.id}
                  ajuste={a}
                  valor={valorDe(skill, preset, ajustes, a)}
                  doEstilo={valorDoEstilo(skill, preset, a)}
                  aoMudar={(valor) => estado.preferir({ ajustes: comAjuste(skill, preset, ajustes, a, valor) })}
                />
              ))}
            </div>
          </details>
        );
      })}
    </section>
  );
}
