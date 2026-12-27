import "./fita.css";
import { useState } from "react";
import { Link } from "react-router-dom";
import { CorteDaFita, relogio, urlDaCapa } from "../api";
import { textos } from "../textos";

interface Props {
  ep: string;
  corte: CorteDaFita;
  aoApontar?: (numero: number | null) => void;
}

/** Um corte em pé, como vai aparecer no celular. */
export function Capa({ ep, corte, aoApontar }: Props) {
  const [falhou, setFalhou] = useState(false);
  const t = textos();
  return (
    <Link
      to={`/episodios/${encodeURIComponent(ep)}/cortes/${corte.numero}`}
      className="capa"
      data-estado={corte.estado}
      onMouseEnter={() => aoApontar?.(corte.numero)}
      onMouseLeave={() => aoApontar?.(null)}
      onFocus={() => aoApontar?.(corte.numero)}
      onBlur={() => aoApontar?.(null)}
    >
      <span className="capa-quadro">
        {corte.video && !falhou ? (
          <img src={urlDaCapa(ep, corte.numero, corte.video)} alt="" loading="lazy" onError={() => setFalhou(true)} />
        ) : (
          <span className="capa-numero" aria-hidden="true">
            {corte.numero}
          </span>
        )}
        <span className="capa-tempo">{relogio(corte.fim - corte.inicio)}</span>
      </span>
      <span className="capa-titulo">
        {corte.numero}. {corte.titulo}
      </span>
      <span className="capa-estado">{t.estados[corte.estado]}</span>
    </Link>
  );
}
