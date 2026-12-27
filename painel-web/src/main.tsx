import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import "@fontsource-variable/schibsted-grotesk";
import { App } from "./App";
import { ProvedorConfirmacao } from "./componentes/Confirmacao";
import { lerIdioma } from "./textos";
import "./estilo.css";

document.documentElement.lang = lerIdioma() === "pt" ? "pt-BR" : "en";

createRoot(document.getElementById("raiz")!).render(
  <StrictMode>
    <BrowserRouter>
      <ProvedorConfirmacao>
        <App />
      </ProvedorConfirmacao>
    </BrowserRouter>
  </StrictMode>,
);
