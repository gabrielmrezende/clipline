import "./paraCriar.css";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { pedir } from "../api";
import { lerIdioma } from "../textos";
import { RAIZ, miniatura } from "./enderecos";
import { chamadaDoEstudio } from "./menu";
import type { Skill } from "./tipos";

const QUANTOS = 8;

/** No Início: o caminho de quem chega com os próprios arquivos. */
export function ParaCriar() {
  const t = chamadaDoEstudio().noInicio;
  return (
    <p className="para-criar">
      {t.frase} <Link to="/criar">{t.link}</Link>
    </p>
  );
}

/** Ao lado do link do episódio: um quadro de cada tipo de vídeo. Cada um abre a página Criar já nele. */
export function TiposDeVideo({ esperar }: { esperar: boolean }) {
  const idioma = lerIdioma();
  const [skills, setSkills] = useState<Skill[] | null>(null);
  const [falhou, setFalhou] = useState(false);
  useEffect(() => {
    let vivo = true;
    pedir<Skill[]>(`${RAIZ}/skills`)
      // Os cortes de um vídeo longo são o campo do link, ao lado.
      .then((todas) => vivo && setSkills(todas.filter((s) => s.miniatura && s.porta !== "cortes").slice(0, QUANTOS)))
      .catch(() => vivo && setFalhou(true)); // sem os quadros, o link da frase continua valendo
    return () => {
      vivo = false;
    };
  }, []);
  const prontas = esperar ? null : skills;
  return (
    <div className="tipos-de-video">
      <ParaCriar />
      {falhou || prontas?.length === 0 ? null : (
        <ul aria-hidden={prontas ? undefined : true}>
          {prontas
            ? prontas.map((s) => (
                <li key={s.id}>
                  <Link to={`/criar?tipo=${encodeURIComponent(s.id)}`}>
                    <img src={miniatura(s.id, 1, idioma)} alt="" width={270} height={480} />
                    {s.nome[idioma] ?? s.nome.pt}
                  </Link>
                </li>
              ))
            : Array.from({ length: QUANTOS }, (_, i) => <li key={i} className="tipo-osso" />)}
        </ul>
      )}
    </div>
  );
}
