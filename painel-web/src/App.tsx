import { Suspense, lazy } from "react";
import { Link, NavLink, Route, Routes, useLocation } from "react-router-dom";
import { AlternarTema } from "./componentes/AlternarTema";
import { ErroDaTela } from "./componentes/ErroDaTela";
import { EsqueletoCorte, EsqueletoTela } from "./componentes/Esqueleto";
import { MarcaClipline } from "./componentes/MarcaClipline";
import { chamadaDoEstudio } from "./estudio/menu";
import { textos } from "./textos";

// Cada tela vem num pedaço próprio, baixado na primeira visita: a lista de episódios não carrega o corte.
const Configuracoes = lazy(() => import("./telas/Configuracoes").then((m) => ({ default: m.Configuracoes })));
const Programar = lazy(() => import("./telas/Programar").then((m) => ({ default: m.Programar })));
const VerCorte = lazy(() => import("./telas/VerCorte").then((m) => ({ default: m.VerCorte })));
const Estudio = lazy(() => import("./estudio/Estudio").then((m) => ({ default: m.Estudio })));
const Entrada = lazy(() => import("./telas/Entrada").then((m) => ({ default: m.Entrada })));
const Episodio = lazy(() => import("./telas/Episodio").then((m) => ({ default: m.Episodio })));
const Inicio = lazy(() => import("./telas/Inicio").then((m) => ({ default: m.Inicio })));

export function App() {
  const { pathname } = useLocation();
  const naEntrada = pathname === "/entrar";
  // A tela do corte e a do vídeo novo usam a largura toda (monitor + folha); o topo acompanha.
  const largo = /\/cortes\/[^/]+$|^\/criar\/./.test(pathname);
  return (
    <>
      <header className={largo ? "topo largo" : "topo"}>
        <div className="topo-dentro">
          <Link to="/" className="marca-link" title={textos().marca.inicio}>
            <MarcaClipline />
          </Link>
          <div className="topo-acoes">
            <AlternarTema />
            {naEntrada ? null : (
              <>
                <NavLink to="/criar" className="topo-link">
                  {chamadaDoEstudio().menu}
                </NavLink>
                <NavLink to="/configuracoes" className="topo-link">
                  {textos().marca.ajustes}
                </NavLink>
              </>
            )}
          </div>
        </div>
      </header>
      <ErroDaTela key={pathname}>
        {/* Enquanto o código da tela chega, o esqueleto dela. */}
        <Suspense fallback={largo ? <EsqueletoCorte /> : <EsqueletoTela />}>
          <Rotas />
        </Suspense>
      </ErroDaTela>
    </>
  );
}

function Rotas() {
  return (
    <Routes>
      <Route path="/entrar" element={<Entrada />} />
      <Route path="/" element={<Inicio />} />
      <Route path="/configuracoes" element={<Configuracoes />} />
      <Route path="/criar/*" element={<Estudio />} />
      <Route path="/episodios/:ep" element={<Episodio />} />
      <Route path="/episodios/:ep/programar" element={<Programar />} />
      <Route path="/episodios/:ep/cortes/:n" element={<VerCorte />} />
      <Route
        path="*"
        element={
          <main className="coluna">
            <h1>{textos().marca.naoAchada}</h1>
            <a href="/">{textos().marca.voltar}</a>
          </main>
        }
      />
    </Routes>
  );
}
