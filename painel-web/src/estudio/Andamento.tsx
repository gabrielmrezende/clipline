import { textosDoEstudio } from "./textos";
import type { Trabalho } from "./tipos";
import { andando, Estado } from "./useProjeto";

/** A etapa que o servidor diz, no idioma do painel. Uma etapa nova aparece como veio. */
export function nomeDaEtapa(etapa: string): string {
  const t = textosDoEstudio().trabalho;
  const [, n, de] = /^vers[aã]o (\d+) de (\d+)$/i.exec(etapa) ?? [];
  if (n) return t.versao(n, de);
  return t.etapas[etapa] ?? (etapa ? etapa.charAt(0).toUpperCase() + etapa.slice(1) : t.comecando);
}

/** Sem número para mostrar, a barra anda sem prometer quanto falta. */
const semMedida = (trabalho: Trabalho) => trabalho.quanto <= 0;

/** O que está sendo feito, por cima do vídeo: a etapa, quanto falta e parar. Parado no meio, o caminho para continuar. */
export function Andamento({ estado, acao }: { estado: Estado; acao?: () => void }) {
  const t = textosDoEstudio();
  const trabalho = estado.projeto?.trabalho;
  if (!trabalho || trabalho.estado === "pronto") return null;
  if (!andando(trabalho)) {
    const parou = trabalho.estado === "parado";
    return (
      <div className="obra" role="alert">
        <strong>{parou ? t.trabalho.parou : t.trabalho.erro}</strong>
        <p>{parou ? t.trabalho.parouTexto : trabalho.mensagem}</p>
        {acao ? (
          <button type="button" className="amarelo" onClick={acao}>
            {parou ? t.trabalho.continuar : t.geral.tentar}
          </button>
        ) : null}
      </div>
    );
  }
  const parte = Math.round(trabalho.quanto * 100);
  const etapa = trabalho.estado === "na fila" ? t.trabalho.naFila : nomeDaEtapa(trabalho.etapa);
  return (
    <div className="obra">
      <strong>{t.trabalho.titulos[trabalho.faz] ?? t.trabalho.titulos.previa}</strong>
      <p role="status">{etapa}</p>
      <div
        className="obra-barra"
        role="progressbar"
        aria-label={t.trabalho.andamento}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={semMedida(trabalho) ? undefined : parte}
        data-sem-medida={semMedida(trabalho) || undefined}
        style={{ "--quanto": trabalho.quanto } as React.CSSProperties}
      >
        <span />
      </div>
      <div className="obra-pe">
        <span>{semMedida(trabalho) ? "" : `${parte}%`}</span>
        <button type="button" disabled={trabalho.estado === "parando"} onClick={() => void estado.parar()}>
          {trabalho.estado === "parando" ? t.trabalho.parando : t.trabalho.parar}
        </button>
      </div>
      {trabalho.etapa === "ouvindo" ? <p className="obra-nota">{t.trabalho.demora}</p> : null}
    </div>
  );
}
