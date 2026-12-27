import { useId } from "react";
import { Correcao, relogio } from "../api";
import { doServidor } from "../servidor";
import { textos } from "../textos";

const A_VISTA = 5;

/** O que a esteira ouviu de um jeito e escreveu de outro. Sem correção nenhuma, nada aparece. */
export function CorrecoesDaLegenda({ correcoes, aoOuvir }: { correcoes: Correcao[]; aoOuvir?: (segundos: number) => void }) {
  const t = textos().corte;
  const id = useId();
  if (!correcoes.length) return null;
  const linha = (c: Correcao, i: number) => (
    <li key={i}>
      {t.corrigi(c.antes, c.depois)}{" "}
      {c.tempo !== null && aoOuvir ? (
        <button type="button" className="discreto" aria-label={t.irPara(relogio(c.tempo))} onClick={() => aoOuvir(c.tempo!)}>
          {relogio(c.tempo)}
        </button>
      ) : null}
      {c.motivo ? <small>{doServidor(c.motivo)}</small> : null}
    </li>
  );
  const resto = correcoes.slice(A_VISTA);
  return (
    <section className="ver-porque ver-corrigi" aria-labelledby={id}>
      <h2 id={id}>{t.legendaMudou}</h2>
      <ul>{correcoes.slice(0, A_VISTA).map(linha)}</ul>
      {resto.length ? (
        <details>
          <summary>{t.mais(resto.length)}</summary>
          <ul>{resto.map((c, i) => linha(c, i + A_VISTA))}</ul>
        </details>
      ) : null}
    </section>
  );
}
