import { KeyboardEvent, ReactNode, useEffect, useId, useState } from "react";
import { lerIdioma } from "../textos";
import { casas, numeroNoLimite } from "./formulario";
import { textosDoEstudio } from "./textos";

export const comVirgula = (n: number, quantas = 0) =>
  n.toLocaleString(lerIdioma() === "pt" ? "pt-BR" : "en", { minimumFractionDigits: 0, maximumFractionDigits: quantas });

interface Base {
  nome: string;
  ajuda?: string;
  /** O que fica ao lado do nome: o botão de voltar ao valor do estilo. */
  acao?: ReactNode;
  desligado?: boolean;
}

/** Nome, controle e ajuda, com a ajuda ligada ao controle para o leitor de tela. */
function Campo({ nome, ajuda, acao, para, valor, children }: Omit<Base, "desligado"> & { para: string; valor?: ReactNode; children: ReactNode }) {
  return (
    <div className="controle">
      <div className="controle-topo">
        <label htmlFor={para}>{nome}</label>
        {acao}
        {valor}
      </div>
      {children}
      {ajuda ? (
        <p className="controle-ajuda" id={`${para}-ajuda`}>
          {ajuda}
        </p>
      ) : null}
    </div>
  );
}

const descrito = (id: string, ajuda?: string) => (ajuda ? `${id}-ajuda` : undefined);

export interface PropsDeslizante extends Base {
  valor: number;
  minimo: number;
  maximo: number;
  passo?: number;
  unidade?: string;
  /** Como o valor é lido: "automático" no zero, por exemplo. */
  dizer?: (valor: number) => string | null;
  aoMudar: (valor: number) => void;
}

/** Um número com o controle deslizante e o campo para escrever o valor exato. */
export function Deslizante({ valor, minimo, maximo, passo = 1, unidade = "", dizer, aoMudar, ...base }: PropsDeslizante) {
  const id = useId();
  const [escrito, setEscrito] = useState<string | null>(null);
  const quantas = casas(passo);
  const texto = comVirgula(valor, Math.max(quantas, 2));
  const lido = dizer?.(valor);

  function guardar() {
    if (escrito === null) return;
    const novo = numeroNoLimite(escrito, { minimo, maximo, passo });
    setEscrito(null);
    if (novo !== null && novo !== valor) aoMudar(novo);
  }

  return (
    <Campo
      {...base}
      para={id}
      valor={
        <span className="controle-numero">
          {lido ? <span aria-hidden="true">{lido}</span> : null}
          <input
            type="text"
            inputMode="decimal"
            aria-label={`${base.nome}${unidade ? ` (${unidade})` : ""}`}
            disabled={base.desligado}
            value={escrito ?? texto}
            onChange={(e) => setEscrito(e.target.value)}
            onBlur={guardar}
            onKeyDown={(e) => {
              if (e.key === "Enter") guardar();
              if (e.key === "Escape") setEscrito(null);
            }}
          />
          {unidade ? <span aria-hidden="true">{unidade}</span> : null}
        </span>
      }
    >
      <input
        id={id}
        type="range"
        min={minimo}
        max={maximo}
        step={passo}
        value={valor}
        disabled={base.desligado}
        aria-describedby={descrito(id, base.ajuda)}
        aria-valuetext={lido ?? `${texto}${unidade ? ` ${unidade}` : ""}`}
        style={{ "--cheio": `${((valor - minimo) / Math.max(1e-9, maximo - minimo)) * 100}%` } as React.CSSProperties}
        onChange={(e) => aoMudar(Number(e.target.value))}
      />
    </Campo>
  );
}

export interface Opcao {
  id: string;
  nome: string;
}

/** Até quatro opções curtas ficam todas à vista; mais que isso, uma lista. */
export function Escolha({
  valor, opcoes, aoMudar, ...base
}: Base & { valor: string; opcoes: Opcao[]; aoMudar: (valor: string) => void }) {
  const id = useId();
  const curtas = opcoes.length <= 4 && opcoes.reduce((soma, o) => soma + o.nome.length, 0) <= 34;
  if (!curtas) {
    return (
      <Campo {...base} para={id}>
        <select id={id} value={valor} disabled={base.desligado} aria-describedby={descrito(id, base.ajuda)} onChange={(e) => aoMudar(e.target.value)}>
          {opcoes.some((o) => o.id === valor) ? null : <option value={valor}>{valor}</option>}
          {opcoes.map((o) => (
            <option key={o.id} value={o.id}>
              {o.nome}
            </option>
          ))}
        </select>
      </Campo>
    );
  }
  return (
    <fieldset className="controle" disabled={base.desligado} aria-describedby={descrito(id, base.ajuda)}>
      <div className="controle-topo">
        <legend>{base.nome}</legend>
        {base.acao}
      </div>
      <div className="segmentos">
        {opcoes.map((o) => (
          <label key={o.id}>
            <input type="radio" name={id} value={o.id} checked={o.id === valor} onChange={() => aoMudar(o.id)} />
            <span>{o.nome}</span>
          </label>
        ))}
      </div>
      {base.ajuda ? (
        <p className="controle-ajuda" id={`${id}-ajuda`}>
          {base.ajuda}
        </p>
      ) : null}
    </fieldset>
  );
}

export function SimNao({ nome, ajuda, acao, desligado, valor, aoMudar }: Base & { valor: boolean; aoMudar: (valor: boolean) => void }) {
  const id = useId();
  return (
    <div className="controle controle-sim">
      <label>
        <input
          type="checkbox"
          role="switch"
          checked={valor}
          disabled={desligado}
          aria-describedby={descrito(id, ajuda)}
          onChange={(e) => aoMudar(e.target.checked)}
        />
        <span className="interruptor" aria-hidden="true" />
        <span>{nome}</span>
      </label>
      {acao}
      {ajuda ? (
        <p className="controle-ajuda" id={`${id}-ajuda`}>
          {ajuda}
        </p>
      ) : null}
    </div>
  );
}

const PRONTAS = ["#FFFFFF", "#0F1014", "#FFE500", "#FF7A1A", "#FF3B4E", "#1E7BFF", "#19C37D"];

/** Cores prontas mais a cor livre do navegador. `vazia` acrescenta a opção automática. */
export function Cor({ valor, vazia = false, aoMudar, ...base }: Base & { valor: string; vazia?: boolean; aoMudar: (valor: string) => void }) {
  const id = useId();
  const t = textosDoEstudio().preparo;
  const atual = valor.toUpperCase();
  const [livre, setLivre] = useState(atual);
  useEffect(() => setLivre(atual), [atual]);
  return (
    <fieldset className="controle" disabled={base.desligado} aria-describedby={descrito(id, base.ajuda)}>
      <div className="controle-topo">
        <legend>{base.nome}</legend>
        {base.acao}
      </div>
      <div className="cores">
        {vazia ? (
          <label className="cor-auto">
            <input type="radio" name={id} checked={!atual} onChange={() => aoMudar("")} />
            <span>{t.semCor}</span>
          </label>
        ) : null}
        {PRONTAS.map((cor) => (
          <label key={cor} className="cor" style={{ "--cor": cor } as React.CSSProperties}>
            <input type="radio" name={id} checked={atual === cor} aria-label={cor} onChange={() => aoMudar(cor)} />
            <span aria-hidden="true" />
          </label>
        ))}
        <label className="cor cor-livre" data-usada={(atual !== "" && !PRONTAS.includes(atual)) || undefined} style={{ "--cor": livre || "#888888" } as React.CSSProperties}>
          <input
            type="color"
            aria-label={`${base.nome}: ${t.corPropria}`}
            value={/^#[0-9A-F]{6}$/.test(livre) ? livre : "#FFFFFF"}
            onChange={(e) => {
              setLivre(e.target.value.toUpperCase());
              aoMudar(e.target.value.toUpperCase());
            }}
          />
          <span aria-hidden="true" />
        </label>
      </div>
      {base.ajuda ? (
        <p className="controle-ajuda" id={`${id}-ajuda`}>
          {base.ajuda}
        </p>
      ) : null}
    </fieldset>
  );
}

export function Escrita({
  valor, linhas = 2, limite = 4000, exemplo, aoMudar, ...base
}: Base & { valor: string; linhas?: number; limite?: number; exemplo?: string; aoMudar: (valor: string) => void }) {
  const id = useId();
  return (
    <Campo {...base} para={id}>
      <textarea
        id={id}
        rows={linhas}
        maxLength={limite}
        placeholder={exemplo}
        value={valor}
        disabled={base.desligado}
        aria-describedby={descrito(id, base.ajuda)}
        onChange={(e) => aoMudar(e.target.value)}
      />
    </Campo>
  );
}

export const MAIOR_LISTA = 30;

/** Uma lista de frases: Enter põe mais uma, e cada uma tem o seu botão de tirar. */
export function Lista({ valor, aoMudar, ...base }: Base & { valor: string[]; aoMudar: (valor: string[]) => void }) {
  const id = useId();
  const t = textosDoEstudio().preparo;
  const [nova, setNova] = useState("");
  const cheia = valor.length >= MAIOR_LISTA;

  function por() {
    const limpa = nova.trim();
    if (!limpa || cheia) return;
    aoMudar([...valor, limpa]);
    setNova("");
  }
  function tecla(e: KeyboardEvent) {
    if (e.key !== "Enter") return;
    e.preventDefault();
    por();
  }

  return (
    <Campo {...base} para={id}>
      {valor.length > 0 ? (
        <ul className="lista-frases">
          {valor.map((frase, i) => (
            <li key={`${i}-${frase}`}>
              <span>{frase}</span>
              <button
                type="button"
                className="discreto so-icone"
                aria-label={t.tirarLinha(frase)}
                disabled={base.desligado}
                onClick={() => aoMudar(valor.filter((_, j) => j !== i))}
              >
                <Icone nome="fechar" />
              </button>
            </li>
          ))}
        </ul>
      ) : null}
      <div className="lista-nova">
        <input
          id={id}
          type="text"
          value={nova}
          maxLength={400}
          placeholder={t.linhaNova}
          disabled={base.desligado || cheia}
          aria-describedby={descrito(id, base.ajuda)}
          onChange={(e) => setNova(e.target.value)}
          onKeyDown={tecla}
        />
        <button type="button" disabled={!nova.trim() || cheia || base.desligado} onClick={por}>
          {t.porLinha}
        </button>
      </div>
    </Campo>
  );
}

const DESENHOS = {
  fechar: "M6 6l12 12M18 6L6 18",
  tocar: "M8 5.2v13.6a.8.8 0 0 0 1.2.7l11-6.8a.8.8 0 0 0 0-1.4l-11-6.8A.8.8 0 0 0 8 5.2Z",
  pausar: "M7 5h3.5v14H7zM13.5 5H17v14h-3.5z",
  desfazer: "M8.5 5 4 9.5 8.5 14M4.5 9.5h9.25a5.25 5.25 0 0 1 0 10.5H9",
  refazer: "M15.5 5 20 9.5 15.5 14M19.5 9.5h-9.25a5.25 5.25 0 0 0 0 10.5H15",
  dividir: "M12 4v16M8.5 8 4.5 12l4 4M15.5 8l4 4-4 4",
  tirar: "M5 7h14M9.5 7V4.8h5V7M7 7l.8 12.2h8.4L17 7M10.4 10.5v5.2M13.6 10.5v5.2",
  trecho: "M5 5v14M19 5v14M8.5 12h7M8.5 12l2.2-2.2M8.5 12l2.2 2.2M15.5 12l-2.2-2.2M15.5 12l-2.2 2.2",
  mais: "M12 5v14M5 12h14",
  pontos: "M5.5 12h.01M12 12h.01M18.5 12h.01",
  subir: "M12 18V6M7 11l5-5 5 5",
  descer: "M12 6v12M7 13l5 5 5-5",
  voltar: "M14.5 5.5 8 12l6.5 6.5",
  trava: "M7.5 11V8a4.5 4.5 0 0 1 9 0v3M6 11h12v8.5H6z",
  olho: "M2.5 12S6 5.500 12 5.500 21.500 12 21.500 12 18 18.500 12 18.500 2.500 12 2.500 12zM12 9.300a2.700 2.700 0 1 0 0 5.400 2.700 2.700 0 0 0 0-5.400z",
  escondido: "M4 4l16 16M9.500 5.900A9 9 0 0 1 12 5.500c6 0 9.500 6.500 9.500 6.500a17 17 0 0 1-2.700 3.500M6 7.700A16.500 16.500 0 0 0 2.500 12S6 18.500 12 18.500a9 9 0 0 0 4-1",
  destrancado: "M7.5 11V8a4.500 4.500 0 0 1 8.700-1.500M6 11h12v8.5H6z",
  certo: "M5 12.5l4.5 4.5L19 7.5",
  enviar: "M12 16V4.5M7 9l5-5 5 5M4.5 15.5v4h15v-4",
  som: "M4.5 9.5v5h3.2l4.3 3.8V5.7L7.7 9.5zM15.5 9a4.2 4.2 0 0 1 0 6M18 6.5a7.8 7.8 0 0 1 0 11",
  mudo: "M4.5 9.5v5h3.2l4.3 3.8V5.7L7.7 9.5zM16 10l4.5 4.5M20.500 10 16 14.5",
  reverter: "M5 5v4.5h4.5M5.600 9.500a7.200 7.200 0 1 1-.7 4.400",
} as const;

export type NomeDoIcone = keyof typeof DESENHOS;

export function Icone({ nome, tamanho = 20 }: { nome: NomeDoIcone; tamanho?: number }) {
  const cheio = nome === "tocar" || nome === "pausar";
  return (
    <svg
      viewBox="0 0 24 24"
      width={tamanho}
      height={tamanho}
      aria-hidden="true"
      focusable="false"
      fill={cheio ? "currentColor" : "none"}
      stroke={cheio ? "none" : "currentColor"}
      strokeWidth={nome === "pontos" ? 3 : 1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={DESENHOS[nome]} />
    </svg>
  );
}
