import { useEffect, useId, useRef, useState } from "react";
import * as api from "./api";
import { Icone, NomeDoIcone } from "./campos";
import { aceita, doPapel } from "./formulario";
import { no, textosDoEstudio } from "./textos";
import type { Entrada, Material, Skill } from "./tipos";
import type { EnvioNaTela, Envios } from "./useEnvios";
import type { Estado } from "./useProjeto";

interface PropsDoBotao {
  rotulo: string;
  nomeCompleto?: string;
  aceita: string;
  varios?: boolean;
  className?: string;
  icone?: NomeDoIcone;
  soIcone?: boolean;
  desligado?: boolean;
  aoEscolher: (arquivos: File[]) => void;
}

/** Um botão que abre a escolha de arquivos do sistema. */
export function BotaoDeArquivo({ rotulo, nomeCompleto, aceita: tipos, varios, className, icone, soIcone, desligado, aoEscolher }: PropsDoBotao) {
  const campo = useRef<HTMLInputElement>(null);
  return (
    <>
      <button
        type="button"
        className={className}
        aria-label={nomeCompleto ?? (soIcone ? rotulo : undefined)}
        title={soIcone ? rotulo : undefined}
        disabled={desligado}
        onClick={() => campo.current?.click()}
      >
        {icone ? <Icone nome={icone} /> : null}
        {soIcone ? null : rotulo}
      </button>
      <input
        ref={campo}
        type="file"
        hidden
        aria-label={nomeCompleto ?? rotulo}
        accept={tipos}
        multiple={varios}
        onChange={(e) => {
          const arquivos = Array.from(e.target.files ?? []);
          e.target.value = ""; // o mesmo arquivo pode ser escolhido de novo depois de um erro
          if (arquivos.length > 0) aoEscolher(arquivos);
        }}
      />
    </>
  );
}

interface Props {
  estado: Estado;
  skill: Skill;
  envios: Envios;
}

/** Cada coisa que este tipo de vídeo recebe, com o que já foi enviado. */
export function Arquivos({ estado, skill, envios }: Props) {
  return (
    <div className="recebe-lista">
      {skill.entradas.map((entrada) => (
        <Recebe key={entrada.papel} entrada={entrada} estado={estado} skill={skill} envios={envios} />
      ))}
      {envios.envios.filter((e) => e.papel === null).length > 0 ? (
        <ul className="materiais">
          {envios.envios
            .filter((e) => e.papel === null)
            .map((e) => (
              <Enviando key={e.chave} envio={e} aoTirar={() => envios.tirar(e.chave)} />
            ))}
        </ul>
      ) : null}
    </div>
  );
}

function Recebe({ entrada, estado, skill, envios }: Props & { entrada: Entrada }) {
  const t = textosDoEstudio().arquivos;
  const projeto = estado.projeto!;
  const meus = doPapel(projeto.materiais, entrada.papel);
  const indo = envios.envios.filter((e) => e.papel === entrada.papel);
  const digita = entrada.tipos.includes("texto");
  const deArquivo = entrada.tipos.filter((tipo) => tipo !== "texto");
  const digitado = meus.find((m) => m.tipo === "texto") ?? null;
  const falta = Math.max(0, entrada.minimo - meus.length);
  const cheio = meus.length + indo.filter((e) => e.fase !== "recusado" && !e.noLugarDe).length >= entrada.maximo;
  const varios = entrada.maximo > 1;
  const arquivos = meus.filter((m) => m !== digitado);

  return (
    <section className="recebe" data-falta={falta > 0 || undefined}>
      <div className="recebe-topo">
        <h3>{no(entrada.nome)}</h3>
        <span data-falta={falta > 0 || undefined}>
          {falta > 0 ? t.falta(falta) : varios ? t.conta(meus.length, entrada.maximo) : meus.length > 0 ? "" : t.opcional}
        </span>
      </div>
      <p className="recebe-ajuda">{no(entrada.ajuda)}</p>
      {digita ? <TextoDigitado entrada={entrada} material={digitado} estado={estado} comArquivo={deArquivo.length > 0} /> : null}
      {arquivos.length + indo.length > 0 ? (
        <ul className="materiais">
          {arquivos.map((m, i) => (
            <Enviado
              key={m.arquivo}
              material={m}
              vez={varios ? [i, arquivos.length] : null}
              entrada={entrada}
              outras={skill.entradas.filter((e) => e === entrada || (e.tipos.includes(m.tipo) && doPapel(projeto.materiais, e.papel).length < e.maximo))}
              estado={estado}
              aoTrocar={(novos) => envios.enviar(novos, skill.entradas, projeto.materiais, { papel: entrada.papel, noLugarDe: m.arquivo })}
            />
          ))}
          {indo.map((e) => (
            <Enviando key={e.chave} envio={e} aoTirar={() => envios.tirar(e.chave)} />
          ))}
        </ul>
      ) : null}
      {cheio || deArquivo.length === 0 ? null : (
        <BotaoDeArquivo
          rotulo={arquivos.length > 0 ? t.mais : varios ? t.escolherVarios : t.escolher}
          nomeCompleto={`${arquivos.length > 0 ? t.mais : t.escolher}: ${no(entrada.nome)}`}
          aceita={aceita(deArquivo)}
          varios={varios}
          icone="mais"
          className="recebe-por"
          desligado={estado.ocupado}
          aoEscolher={(novos) => envios.enviar(novos, skill.entradas, projeto.materiais, { papel: entrada.papel })}
        />
      )}
    </section>
  );
}

const ESPERA_DO_TEXTO_MS = 700;

function TextoDigitado({ entrada, material, estado, comArquivo }: { entrada: Entrada; material: Material | null; estado: Estado; comArquivo: boolean }) {
  const t = textosDoEstudio().arquivos;
  const id = useId();
  const gravado = material?.texto ?? "";
  const [texto, setTexto] = useState(gravado.trimEnd());
  const relogio = useRef<ReturnType<typeof setTimeout>>();
  const agora = useRef(texto);
  const enviado = useRef(gravado.trimEnd());
  const projeto = estado.projeto!;

  function gravar() {
    clearTimeout(relogio.current);
    const novo = agora.current;
    if (novo.trim() === enviado.current.trim()) return;
    enviado.current = novo;
    void estado.pedir(() => api.digitarTexto(projeto.id, entrada.papel, novo));
  }
  const gravarAgora = useRef(gravar);
  gravarAgora.current = gravar;
  useEffect(() => () => gravarAgora.current(), []); // sair da tela não perde o que foi escrito

  return (
    <div className="digitado">
      <textarea
        id={id}
        rows={6}
        maxLength={50_000}
        aria-label={t.texto(no(entrada.nome))}
        placeholder={comArquivo ? t.textoOuArquivo : undefined}
        value={texto}
        disabled={estado.ocupado}
        onChange={(e) => {
          setTexto(e.target.value);
          agora.current = e.target.value;
          clearTimeout(relogio.current);
          relogio.current = setTimeout(gravar, ESPERA_DO_TEXTO_MS);
        }}
        onBlur={gravar}
      />
    </div>
  );
}

const DO_TIPO: Record<string, NomeDoIcone> = { audio: "som", texto: "dividir", video: "tocar", imagem: "enviar" };

export function Miniatura({ material }: { material: Material }) {
  if (material.tipo === "imagem") return <img src={material.url} alt="" loading="lazy" />;
  if (material.tipo === "video") return <video src={`${material.url}#t=0.6`} muted playsInline preload="metadata" tabIndex={-1} aria-hidden="true" />;
  return <Icone nome={DO_TIPO[material.tipo] ?? "som"} />;
}

interface PropsDoEnviado {
  material: Material;
  /** [posição, quantos], quando a ordem importa. */
  vez: [number, number] | null;
  entrada: Entrada;
  outras: Entrada[];
  estado: Estado;
  aoTrocar: (arquivos: File[]) => void;
}

function Enviado({ material, vez, entrada, outras, estado, aoTrocar }: PropsDoEnviado) {
  const t = textosDoEstudio().arquivos;
  const projeto = estado.projeto!;
  const arrumar = (campos: { papel?: string; posicao?: number }) =>
    void estado.pedir(() => api.arrumarArquivo(projeto.id, material.arquivo, campos));
  return (
    <li className="material">
      <span className="material-foto">
        <Miniatura material={material} />
      </span>
      <div className="material-meio">
        <span className="material-nome">{material.nome}</span>
        {outras.length > 1 ? (
          <select aria-label={t.servePara(material.nome)} value={entrada.papel} disabled={estado.ocupado} onChange={(e) => arrumar({ papel: e.target.value })}>
            {outras.map((e) => (
              <option key={e.papel} value={e.papel}>
                {no(e.nome)}
              </option>
            ))}
          </select>
        ) : null}
      </div>
      <div className="material-acoes">
        {vez && vez[1] > 1 ? (
          <>
            <button type="button" className="discreto so-icone" aria-label={t.subir(material.nome)} disabled={vez[0] === 0 || estado.ocupado} onClick={() => arrumar({ posicao: vez[0] - 1 })}>
              <Icone nome="subir" />
            </button>
            <button type="button" className="discreto so-icone" aria-label={t.descer(material.nome)} disabled={vez[0] === vez[1] - 1 || estado.ocupado} onClick={() => arrumar({ posicao: vez[0] + 1 })}>
              <Icone nome="descer" />
            </button>
          </>
        ) : null}
        <BotaoDeArquivo rotulo={t.trocar} nomeCompleto={t.trocarO(material.nome)} aceita={aceita(entrada.tipos)} className="discreto" desligado={estado.ocupado} aoEscolher={aoTrocar} />
        <button
          type="button"
          className="discreto so-icone"
          aria-label={t.tirarO(material.nome)}
          title={t.tirar}
          disabled={estado.ocupado}
          onClick={() => void estado.pedir(() => api.tirarArquivo(projeto.id, material.arquivo))}
        >
          <Icone nome="tirar" />
        </button>
      </div>
    </li>
  );
}

export function Enviando({ envio, aoTirar }: { envio: EnvioNaTela; aoTirar: () => void }) {
  const t = textosDoEstudio().arquivos;
  const parte = Math.round(envio.parte * 100);
  if (envio.fase === "recusado") {
    return (
      <li className="material material-recusado" role="alert">
        <div className="material-meio">
          <strong className="material-nome">{t.recusado(envio.nome)}</strong>
          <span>{envio.erro}</span>
        </div>
        <button type="button" className="discreto so-icone" aria-label={textosDoEstudio().geral.fechar} onClick={aoTirar}>
          <Icone nome="fechar" />
        </button>
      </li>
    );
  }
  return (
    <li className="material material-indo">
      <div className="material-meio">
        <span className="material-nome">{envio.nome}</span>
        <div
          className="envio-barra"
          role="progressbar"
          aria-label={t.enviando(envio.nome, parte)}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={parte}
          style={{ "--quanto": envio.parte } as React.CSSProperties}
        >
          <span />
        </div>
        <small>{envio.fase === "esperando" ? t.esperando : envio.fase === "conferindo" ? t.conferindo : `${parte}%`}</small>
      </div>
      <button type="button" className="discreto so-icone" aria-label={`${t.pararEnvio}: ${envio.nome}`} onClick={aoTirar}>
        <Icone nome="fechar" />
      </button>
    </li>
  );
}
