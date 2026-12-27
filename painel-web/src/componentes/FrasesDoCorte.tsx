import "./frasesDoCorte.css";
import { useEffect, useId, useState } from "react";
import { FraseDoCorte, PedidoFrases, lerFrases, relogio } from "../api";
import { frase } from "../frase";
import { textos } from "../textos";

const LETRAS = 70; // de cada lado da emenda: o bastante para ouvir na cabeça se a fala continua fazendo sentido

const fim = (texto: string) => (texto.length <= LETRAS ? texto : `… ${texto.slice(-LETRAS).replace(/^\S*\s/, "")}`);
const comeco = (texto: string) => (texto.length <= LETRAS ? texto : `${texto.slice(0, LETRAS).replace(/\s\S*$/, "")} …`);
const chave = (f: FraseDoCorte) => `${f.inicio}-${f.fim}`;

/** O que é dito no corte, frase por frase: tocar numa mostra o que dá para fazer com ela. */
export function FrasesDoCorte({ ep, n, sinal, ocupado, aoOuvir, aoMudar }: {
  ep: string;
  n: string;
  /** Muda quando o corte é refeito: as frases são lidas de novo. */
  sinal: number;
  ocupado: boolean;
  aoOuvir: (segundos: number) => void;
  aoMudar: (corpo: PedidoFrases) => void;
}) {
  const t = textos().corte.frases;
  const id = useId();
  const [aberta, setAberta] = useState(false);
  const [lista, setLista] = useState<FraseDoCorte[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [tocada, setTocada] = useState<string | null>(null);

  useEffect(() => {
    if (!aberta) return;
    let vivo = true;
    setErro(null);
    setTocada(null);
    lerFrases(ep, n)
      .then((frases) => vivo && setLista(frases))
      .catch((x) => vivo && setErro(frase(x)));
    return () => {
      vivo = false;
    };
  }, [aberta, ep, n, sinal]);

  return (
    <details className="frases" onToggle={(e) => setAberta(e.currentTarget.open)}>
      <summary>{t.titulo}</summary>
      <p className="ver-suave">{t.ajuda}</p>
      {erro ? (
        <p role="alert" className="mensagem-erro">
          {erro}
        </p>
      ) : null}
      {lista && lista.length === 0 ? <p className="ver-suave">{t.nenhuma}</p> : null}
      <ul>
        {lista?.map((f, i) => {
          const aqui = tocada === chave(f);
          return (
            <li key={chave(f)} data-fora={f.fora || undefined} data-tocada={aqui || undefined}>
              <button
                type="button"
                className="frase"
                aria-expanded={aqui}
                aria-controls={`${id}-${i}`}
                onClick={() => setTocada(aqui ? null : chave(f))}
              >
                <span className="frase-tempo">{f.em === null ? "" : relogio(f.em)}</span>
                <span className="frase-texto">
                  {f.fora ? <span className="so-leitor">{t.fora}: </span> : null}
                  {f.texto}
                </span>
              </button>
              {aqui ? (
                <div id={`${id}-${i}`} className="frase-opcoes">
                  <Opcoes f={f} antes={ultima(lista, i)} depois={primeira(lista, i)} ocupado={ocupado} aoOuvir={aoOuvir} aoMudar={aoMudar} />
                </div>
              ) : null}
            </li>
          );
        })}
      </ul>
    </details>
  );
}

const ultima = (lista: FraseDoCorte[], i: number) => lista.slice(0, i).reverse().find((f) => !f.fora)?.texto ?? "";
const primeira = (lista: FraseDoCorte[], i: number) => lista.slice(i + 1).find((f) => !f.fora)?.texto ?? "";

function Opcoes({ f, antes, depois, ocupado, aoOuvir, aoMudar }: {
  f: FraseDoCorte;
  antes: string;
  depois: string;
  ocupado: boolean;
  aoOuvir: (segundos: number) => void;
  aoMudar: (corpo: PedidoFrases) => void;
}) {
  const t = textos().corte.frases;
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
  return (
    <>
      {f.porque_fica ? (
        <p>{t.fica(f.porque_fica)}</p>
      ) : (
        <p>
          {t.ficaAssim} <q>{fim(antes)}</q> <span aria-hidden="true">/</span> <q>{comeco(depois)}</q>
        </p>
      )}
      {repetido ? <p>{t.comeco(repetido.texto)}</p> : null}
      <div className="frase-acoes">
        {f.porque_fica ? null : (
          <button type="button" disabled={ocupado} onClick={() => aoMudar({ tirar: [[f.inicio, f.fim]] })}>
            {t.tirar}
          </button>
        )}
        {repetido ? (
          <button type="button" disabled={ocupado} onClick={() => aoMudar({ tirar: [[repetido.inicio, repetido.fim]] })}>
            {t.tirarComeco}
          </button>
        ) : null}
        <button type="button" className="discreto" onClick={() => aoOuvir(f.em ?? 0)}>
          {t.ouvir}
        </button>
      </div>
    </>
  );
}
