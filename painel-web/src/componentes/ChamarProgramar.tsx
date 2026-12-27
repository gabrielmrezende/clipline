import { Link } from "react-router-dom";
import { EpisodioDaTela } from "../api";
import { textos } from "../textos";

/** O caminho para pôr data nos cortes aprovados; com todos na fila, para ver ou cancelar o que está marcado. */
export function ChamarProgramar({ episodio }: { episodio: EpisodioDaTela }) {
  const t = textos().programar;
  const { nome, para_programar: esperam, programados } = episodio;
  if (!esperam && !programados) return null;
  return (
    <p className="chamar-programar">
      <Link to={`/episodios/${encodeURIComponent(nome)}/programar`}>{esperam ? t.chamar(esperam, programados > 0) : t.ver(programados)}</Link>
    </p>
  );
}
