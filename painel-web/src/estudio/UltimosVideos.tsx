import "./criar.css";
import { Link } from "react-router-dom";
import * as api from "./api";
import { Video, useVideos } from "./MeusVideos";
import { textosDoEstudio } from "./textos";
import { useLeitura } from "./useLeitura";

const QUANTOS = 6;

/** No Início: os vídeos mais novos feitos na página Criar, para continuar de onde parou. Sem nenhum, a seção não aparece. */
export function UltimosVideos() {
  const t = textosDoEstudio().meus;
  const { videos } = useVideos();
  const { dados: skills } = useLeitura(api.lerSkills);
  if (!videos?.length) return null;
  return (
    <section aria-labelledby="ultimos-videos" className="ultimos">
      <div className="ultimos-topo">
        <h2 id="ultimos-videos">{t.titulo}</h2>
        {videos.length > QUANTOS ? <Link to="/criar#meus-videos">{t.todos}</Link> : null}
      </div>
      <ul className="contato">
        {videos.slice(0, QUANTOS).map((v) => (
          <Video key={v.id} video={v} skill={skills?.find((s) => s.id === v.skill)} />
        ))}
      </ul>
    </section>
  );
}
