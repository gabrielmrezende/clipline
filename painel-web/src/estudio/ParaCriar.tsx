import { Link } from "react-router-dom";
import { chamadaDoEstudio } from "./menu";

/** No Início, embaixo do link do vídeo longo: o caminho de quem chega com os próprios arquivos. */
export function ParaCriar() {
  const t = chamadaDoEstudio().noInicio;
  return (
    <p className="para-criar">
      {t.frase}{" "}
      <Link to="/criar" style={{ color: "inherit", fontWeight: 700 }}>
        {t.link}
      </Link>
    </p>
  );
}
