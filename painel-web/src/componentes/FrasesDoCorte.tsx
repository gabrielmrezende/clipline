import "./frasesDoCorte.css";
import { Fragment, MouseEvent, useEffect, useId, useState } from "react";
import { FraseDoCorte, PedidoFrases, lerFrases, relogio } from "../api";
import { frase } from "../frase";
import { doServidor } from "../servidor";
import { textos } from "../textos";
import { Ajuste } from "./Ajuste";

const LETRAS = 70; // de cada lado da emenda: o bastante para ouvir na cabeça se a fala continua fazendo sentido

const fim = (texto: string) => (texto.length <= LETRAS ? texto : `… ${texto.slice(-LETRAS).replace(/^\S*\s/, "")}`);
const comeco = (texto: string) => (texto.length <= LETRAS ? texto : `${texto.slice(0, LETRAS).replace(/\s\S*$/, "")} …`);
const chave = (f: FraseDoCorte) => `${f.inicio}-${f.fim}`;
const limpa = (texto: string) => texto.replace(/[,;:.]+$/, "");

interface Linha {
  f: FraseDoCorte;
  /** As palavras que já saíram do meio desta frase. */
  tiradas: FraseDoCorte[];
}

/** As frases na ordem, cada uma com as palavras que saíram dela: tirar um "né" não cria uma linha nova na lista. */
function linhas(lista: FraseDoCorte[]): Linha[] {
  const inteiras = lista.filter((f) => !f.fora);
  const dona = (t: FraseDoCorte) => inteiras.find((f) => f.inicio <= t.inicio && t.fim <= f.fim);
  return lista
    .filter((f) => !f.fora || !dona(f))
    .map((f) => ({ f, tiradas: f.fora ? [] : lista.filter((t) => t.fora && dona(t) === f) }));
}

interface Mexer {
  ocupado: boolean;
  aoOuvir: (segundos: number) => void;
  aoMudar: (corpo: PedidoFrases) => void;
}

/** O que é dito no corte, frase por frase: tocar numa mostra o que dá para fazer com ela. */
export function FrasesDoCorte(props: Mexer & {
  ep: string;
  n: string;
  /** Muda quando o corte é refeito: as frases são lidas de novo. */
  sinal: number;
}) {
  return (
    <Ajuste titulo={textos().corte.frases.titulo} classe="frases">
      <Lista {...props} />
    </Ajuste>
  );
}

function Lista({ ep, n, sinal, ...mexer }: Mexer & { ep: string; n: string; sinal: number }) {
  const t = textos().corte.frases;
  const id = useId();
  const [lista, setLista] = useState<FraseDoCorte[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [tocada, setTocada] = useState<string | null>(null);
  const [marcadas, setMarcadas] = useState<number[]>([]);

  useEffect(() => {
    let vivo = true;
    setErro(null);
    setTocada(null);
    lerFrases(ep, n)
      .then((frases) => vivo && setLista(frases))
      .catch((x) => vivo && setErro(frase(x)));
    return () => {
      vivo = false;
    };
  }, [ep, n, sinal]);

  function tocar(e: MouseEvent, f: FraseDoCorte) {
    const solta = (e.target as Element).closest<HTMLElement>("[data-solta]")?.dataset.solta;
    const aqui = tocada === chave(f);
    if (solta !== undefined) {
      const qual = Number(solta);
      setMarcadas(!aqui ? [qual] : (m) => (m.includes(qual) ? m.filter((i) => i !== qual) : [...m, qual]));
      setTocada(chave(f));
      return;
    }
    setMarcadas([]);
    setTocada(aqui ? null : chave(f));
  }

  const todas = lista ? linhas(lista) : [];
  return (
    <>
      <p className="ver-suave">{t.ajuda}</p>
      {erro ? (
        <p role="alert" className="mensagem-erro">
          {erro}
        </p>
      ) : null}
      {lista && lista.length === 0 ? <p className="ver-suave">{t.nenhuma}</p> : null}
      <ul>
        {todas.map((linha, i) => {
          const { f } = linha;
          const aqui = tocada === chave(f);
          return (
            <li key={chave(f)} data-fora={f.fora || undefined} data-tocada={aqui || undefined}>
              <button type="button" className="frase" aria-expanded={aqui} aria-controls={`${id}-${i}`} onClick={(e) => tocar(e, f)}>
                <span className="frase-tempo">{f.em === null ? "" : relogio(f.em)}</span>
                <span className="frase-texto">
                  {f.fora ? <span className="so-leitor">{t.fora}: </span> : null}
                  <Fala linha={linha} marcadas={aqui ? marcadas : []} />
                </span>
              </button>
              {aqui ? (
                <div id={`${id}-${i}`} className="frase-opcoes">
                  <Opcoes linha={linha} antes={vizinha(todas.slice(0, i).reverse())} depois={vizinha(todas.slice(i + 1))}
                    marcadas={marcadas} aoMarcar={setMarcadas} {...mexer} />
                </div>
              ) : null}
            </li>
          );
        })}
      </ul>
    </>
  );
}

const vizinha = (lista: Linha[]) => lista.find((l) => !l.f.fora)?.f.texto ?? "";

/** A frase, com as palavras que podem sair sublinhadas e as que já saíram riscadas no lugar delas. */
function Fala({ linha: { f, tiradas }, marcadas }: { linha: Linha; marcadas: number[] }) {
  if (!f.palavras?.length) return <>{f.texto}</>;
  const soltas = f.soltas ?? [];
  const pedacos: { em: number; texto: string; solta?: number; fora?: boolean }[] = tiradas.map((x) => ({ em: x.inicio, texto: x.texto, fora: true }));
  for (let i = 0; i < f.palavras.length; i++) {
    const solta = soltas.findIndex(([a, b]) => a <= i && i <= b);
    const ate = solta < 0 ? i : soltas[solta][1];
    const texto = f.palavras.slice(i, ate + 1).map((p) => p.texto).join(" ");
    pedacos.push({ em: f.palavras[i].inicio, texto, solta: solta < 0 ? undefined : solta });
    i = ate;
  }
  pedacos.sort((a, b) => a.em - b.em);
  return (
    <>
      {pedacos.map((p, i) => (
        <Fragment key={i}>
          {i ? " " : ""}
          {p.fora ? (
            <del>{p.texto}</del>
          ) : p.solta !== undefined ? (
            <span className="solta" data-solta={p.solta} data-marcada={marcadas.includes(p.solta) || undefined}>
              {p.texto}
            </span>
          ) : (
            p.texto
          )}
        </Fragment>
      ))}
    </>
  );
}

function Opcoes({ linha: { f, tiradas }, antes, depois, marcadas, aoMarcar, ocupado, aoOuvir, aoMudar }: Mexer & {
  linha: Linha;
  antes: string;
  depois: string;
  marcadas: number[];
  aoMarcar: (m: number[]) => void;
}) {
  const t = textos().corte.frases;
  const id = useId();
  const palavras = f.palavras ?? [];
  const soltas = (f.soltas ?? []).map(([a, b], i) => ({
    i,
    a,
    b,
    texto: limpa(palavras.slice(a, b + 1).map((p) => p.texto).join(" ")),
    tempo: [palavras[a].inicio, palavras[b].fim] as [number, number],
  }));
  if (f.fora) {
    return (
      <>
        <p>{t.fora}.</p>
        <button type="button" disabled={ocupado} onClick={() => aoMudar({ devolver: [[f.inicio, f.fim]] })}>
          {t.voltar}
        </button>
      </>
    );
  }
  const repetido = f.recomeco;
  const saem = soltas.filter((s) => marcadas.includes(s.i));
  const fica = palavras.filter((_, i) => !saem.some((s) => s.a <= i && i <= s.b)).map((p) => p.texto).join(" ");
  return (
    <>
      {saem.length ? (
        <p>
          {t.ficaAssim} <q>{fica}</q>
        </p>
      ) : f.porque_fica ? (
        <p>{t.fica(doServidor(f.porque_fica))}</p>
      ) : (
        <p>
          {t.ficaAssim} {antes ? <q>{fim(antes)}</q> : null}
          {antes && depois ? <span aria-hidden="true"> / </span> : null}
          {depois ? <q>{comeco(depois)}</q> : null}
        </p>
      )}
      {repetido && !saem.length ? <p>{t.comeco(repetido.texto)}</p> : null}
      {soltas.length ? (
        <div className="frase-soltas" role="group" aria-labelledby={id}>
          <span id={id}>{t.soUmaPalavra}</span>
          {soltas.map((s) => {
            const marcada = marcadas.includes(s.i);
            return (
              <button key={s.i} type="button" aria-pressed={marcada} onClick={() => aoMarcar(marcada ? marcadas.filter((m) => m !== s.i) : [...marcadas, s.i])}>
                {s.texto}
              </button>
            );
          })}
        </div>
      ) : null}
      <div className="frase-acoes">
        {saem.length ? (
          <button type="button" className="primario" disabled={ocupado} onClick={() => aoMudar({ tirar: saem.map((s) => s.tempo) })}>
            {t.tirarPalavras(saem.map((s) => s.texto))}
          </button>
        ) : f.porque_fica ? null : (
          <button type="button" disabled={ocupado} onClick={() => aoMudar({ tirar: [[f.inicio, f.fim]] })}>
            {t.tirar}
          </button>
        )}
        {repetido && !saem.length ? (
          <button type="button" disabled={ocupado} onClick={() => aoMudar({ tirar: [[repetido.inicio, repetido.fim]] })}>
            {t.tirarComeco}
          </button>
        ) : null}
        {tiradas.map((x) => (
          <button key={chave(x)} type="button" disabled={ocupado} onClick={() => aoMudar({ devolver: [[x.inicio, x.fim]] })}>
            {t.voltarPalavra(limpa(x.texto))}
          </button>
        ))}
        <button type="button" className="discreto" onClick={() => aoOuvir(f.em ?? 0)}>
          {t.ouvir}
        </button>
      </div>
    </>
  );
}
