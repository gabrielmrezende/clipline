import "./fita.css";
import { CSSProperties } from "react";
import { CorteDaFita, relogio } from "../api";
import { textos } from "../textos";

interface Props {
  duracao: number;
  cortes: CorteDaFita[];
  /** O corte apontado agora (o mouse ou o foco na capa dele) ou o que está aberto. */
  aceso?: number | null;
  /** Baixinha e sem os tempos: o mapa do episódio na tela do corte. */
  fina?: boolean;
}

const LARGURA_MINIMA = 0.6; // % da fita: um corte de 1 min num episódio de 3 h ainda aparece

/** A conversa inteira, com cada corte marcado no ponto de onde saiu. As capas embaixo são os links. */
export function Fita({ duracao, cortes, aceso = null, fina = false }: Props) {
  const fim = Math.max(duracao, ...cortes.map((c) => c.fim), 1);
  const t = textos().episodios;
  return (
    <div className={fina ? "fita fina" : "fita"} role="img" aria-label={t.fita(cortes.length, relogio(fim))}>
      <div className="fita-pista">
        {cortes.map((c) => (
          <span
            key={c.numero}
            className="fita-corte"
            data-estado={c.estado}
            data-aceso={aceso === c.numero || undefined}
            style={
              {
                left: `${(c.inicio / fim) * 100}%`,
                width: `${Math.max(LARGURA_MINIMA, ((c.fim - c.inicio) / fim) * 100)}%`,
                "--em": c.inicio / fim,
              } as CSSProperties
            }
          />
        ))}
      </div>
      {fina ? null : (
        <div className="fita-tempo" aria-hidden="true">
          <span>0:00</span>
          <span>{relogio(fim)}</span>
        </div>
      )}
    </div>
  );
}
