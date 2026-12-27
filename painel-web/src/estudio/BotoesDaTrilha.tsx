import { Icone, type NomeDoIcone } from "./campos";
import { nomeDaTrilha } from "./linha";
import { textosDoEstudio } from "./textos";
import type { MarcaDaTrilha, Mudanca, Trilha } from "./tipos";

const ICONES: Record<MarcaDaTrilha, [NomeDoIcone, NomeDoIcone]> = {
  calada: ["som", "mudo"],
  escondida: ["olho", "escondido"],
  trancada: ["destrancado", "trava"],
};

/** O que cada trilha aceita: letra não tem som, e som não aparece. */
export const marcasDa = (trilha: Trilha): MarcaDaTrilha[] =>
  trilha.tipo === "som" ? ["calada", "trancada"] : trilha.papel === "principal" ? ["calada", "escondida", "trancada"] : ["escondida", "trancada"];

/** Calar, esconder e trancar uma trilha inteira. O que ela tem continua lá: é só ligar de novo. */
export function BotoesDaTrilha({ trilha, desligado, aoMudar }: { trilha: Trilha; desligado: boolean; aoMudar: (...mudancas: Mudanca[]) => void }) {
  const t = textosDoEstudio().fita;
  return (
    <span className="trilha-botoes">
      {marcasDa(trilha).map((marca) => {
        const ligada = !!trilha[marca];
        const nome = t.marcas[marca](nomeDaTrilha(trilha));
        return (
          <button
            key={marca}
            type="button"
            aria-pressed={ligada}
            aria-label={nome}
            title={nome}
            disabled={desligado}
            onClick={() => aoMudar({ faz: "trilha", trilha: trilha.id, campos: { [marca]: !ligada } })}
          >
            <Icone nome={ICONES[marca][ligada ? 1 : 0]} tamanho={16} />
          </button>
        );
      })}
    </span>
  );
}
