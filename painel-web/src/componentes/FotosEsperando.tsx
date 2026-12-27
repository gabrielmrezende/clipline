import { ReactNode, useState } from "react";
import { continuarEpisodio } from "../api";
import { frase } from "../frase";
import { textos } from "../textos";

/** O ok do dono para as fotos que o agente já escolheu: um clique vale para todos os cortes do episódio. */
export function FotosEsperando({ ep, quantas, aoPedir, depois }: { ep: string; quantas: number; aoPedir?: () => void; depois?: ReactNode }) {
  const t = textos().fotos;
  const [estado, setEstado] = useState<"" | "enviando" | "pedido">("");
  const [erro, setErro] = useState<string | null>(null);
  if (!quantas && estado !== "pedido") return null;

  async function pedir() {
    setEstado("enviando");
    setErro(null);
    try {
      await continuarEpisodio(ep, true);
      setEstado("pedido");
      aoPedir?.();
    } catch (x) {
      setEstado("");
      setErro(frase(x));
    }
  }

  if (estado === "pedido") {
    return (
      <div className="fotos-esperando" role="status">
        <p>{t.pedido}</p>
        {depois}
      </div>
    );
  }
  return (
    <div className="fotos-esperando">
      <p>{t.esperam(quantas)}</p>
      <button type="button" disabled={estado === "enviando"} onClick={() => void pedir()}>
        {t.colocar}
      </button>
      {erro ? (
        <p role="alert" className="mensagem-erro">
          {erro}
        </p>
      ) : null}
    </div>
  );
}
