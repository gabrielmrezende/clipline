import "./escolhaDeFormato.css";
import { useId } from "react";
import type { FormatoDoVideo, Medidas } from "../api";
import { doServidor } from "../servidor";
import { textos } from "../textos";
import { moldura } from "./formato";

/** Um retângulo na proporção do vídeo. As quatro têm a mesma área, para nenhuma parecer maior. */
export function DesenhoDoFormato({ medidas }: { medidas: Medidas }) {
  return (
    <span className="formato-desenho" aria-hidden="true" {...moldura(medidas)}>
      <span />
    </span>
  );
}

interface Props {
  formatos: FormatoDoVideo[];
  escolhido: string;
  doCanal: string;
  aoEscolher: (formato: string) => void;
}

/** O tamanho dos cortes de um episódio novo. */
export function EscolhaDeFormato({ formatos, escolhido, doCanal, aoEscolher }: Props) {
  const t = textos().pedir;
  const id = useId();
  return (
    <fieldset className="formatos">
      <legend>{t.formato}</legend>
      <div className="formatos-opcoes">
        {formatos.map((f) => (
          <label key={f.formato} className="formato">
            <input
              type="radio"
              name={`${id}-formato`}
              value={f.formato}
              checked={f.formato === escolhido}
              onChange={() => aoEscolher(f.formato!)}
            />
            <DesenhoDoFormato medidas={f} />
            <span className="formato-texto">
              <span className="formato-nome">
                {f.formato} {f.formato === doCanal ? <span className="formato-canal">{t.formatoDoCanal}</span> : null}
              </span>
              <small>{doServidor(f.descricao)}</small>
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}
