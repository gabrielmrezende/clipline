import { useNavigate, Link } from "react-router-dom";
import { CorteDaFita, EpisodioDaTela, urlDaCapa } from "../api";
import { textos } from "../textos";
import { abrirCorte } from "../transicao";
import { Quadro, enderecoDoCorte } from "./Capa";
import { medidasDe, moldura, proporcaoDe } from "./formato";

export interface Espera {
  ep: string;
  corte: CorteDaFita;
}

/** Os cortes prontos que esperam a pessoa, do episódio mais novo para o mais antigo. */
export function esperando(episodios: EpisodioDaTela[]): Espera[] {
  return episodios.flatMap((e) =>
    e.cortes.filter((c) => (c.estado === "para ver" || c.estado === "revisar") && c.video).map((corte) => ({ ep: e.nome, corte })),
  );
}

/** Ao lado do campo do link: o próximo corte para ver, a um toque. Os seguintes aparecem atrás dele. */
export function ParaVer({ fila }: { fila: Espera[] }) {
  const navegar = useNavigate();
  const t = textos().paraVer;
  const [primeiro, ...resto] = fila;
  if (!primeiro) return null;
  const { ep, corte } = primeiro;
  const para = enderecoDoCorte(ep, corte.numero);
  const capa = urlDaCapa(ep, corte.numero, corte.video!);
  const atras = resto.filter((r) => proporcaoDe(r.corte) === proporcaoDe(corte)).slice(0, 2); // na pilha, só capas do mesmo tamanho
  return (
    <Link
      to={para}
      className="para-ver"
      {...moldura(corte)}
      onClick={(e) => abrirCorte(e, navegar, para, { capa, titulo: corte.titulo, ...medidasDe(corte) })}
    >
      <span className="para-ver-pilha">
        {atras.map((r, i) => (
          <img key={`${r.ep}/${r.corte.numero}`} src={urlDaCapa(r.ep, r.corte.numero, r.corte.video!)} alt="" data-atras={i + 1} />
        ))}
        <Quadro ep={ep} corte={corte} />
      </span>
      <span className="para-ver-texto">
        <span className="para-ver-conta">{t.conta(fila.length)}</span>
        <span className="para-ver-titulo">{corte.titulo}</span>
        <span className="para-ver-acao">{t.assistir}</span>
      </span>
    </Link>
  );
}
