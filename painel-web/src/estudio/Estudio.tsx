import "./estudio.css";
import { Route, Routes } from "react-router-dom";
import { Criar } from "./Criar";
import { TelaDoProjeto } from "./TelaDoProjeto";

/** A página Criar: a biblioteca com os vídeos já começados, e cada vídeo. A parte aberta do vídeo fica em `?parte=`: trocar
 * de parte não desmonta a tela, e um envio em andamento continua. */
export function Estudio() {
  return (
    <Routes>
      <Route index element={<Criar />} />
      <Route path=":id" element={<TelaDoProjeto />} />
    </Routes>
  );
}
