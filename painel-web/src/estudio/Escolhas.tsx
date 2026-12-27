import { useEffect, useState } from "react";
import { copiarTexto } from "../copiar";
import { Motivo } from "./CamposDoItem";
import { doServidor } from "./frases";
import { tempo } from "./linha";
import { textosDoEstudio } from "./textos";
import type { Projeto } from "./tipos";

interface Props {
  projeto: Projeto;
  /** O agente instalado agora: a proposta por regras pode ser refeita por ele. */
  agente: string;
  aoIr: (id: string) => void;
}

const NOMES: Record<string, string> = { claude: "Claude Code", codex: "Codex" };
const POR_REGRAS = "regras simples";
const POUCAS = 6;

/** Por que o vídeo ficou assim: cada escolha com o motivo e o trecho de onde veio, os avisos e os créditos. */
export function Escolhas({ projeto, agente, aoIr }: Props) {
  const t = textosDoEstudio();
  const [todas, setTodas] = useState(false);
  const { decisoes, origem, perdidas, problemas, creditos } = projeto;
  const porRegras = !origem || origem === POR_REGRAS;
  // Que foi por regras já está dito em cima, com o que fazer.
  const avisos = [...problemas.map((p) => p.mensagem), ...projeto.avisos.filter((a) => !(porRegras && /regras simples/.test(a)))];
  const vistas = todas ? decisoes : decisoes.slice(0, POUCAS);
  return (
    <div className="escolhas">
      <h2 tabIndex={-1}>{t.escolhas.titulo}</h2>
      <p className="lateral-nota">
        {porRegras ? `${t.escolhas.porRegras} ${agente ? t.escolhas.agora : t.escolhas.comoTerAgente}` : t.escolhas.porAgente(NOMES[origem] ?? origem)}
      </p>
      {avisos.length > 0 ? (
        <section className="avisos">
          <h3>{t.escolhas.avisos}</h3>
          <ul>
            {avisos.map((a) => (
              <li key={a}>{doServidor(a)}</li>
            ))}
          </ul>
        </section>
      ) : null}
      {perdidas.length > 0 ? (
        <section className="avisos">
          <h3>{t.escolhas.perdidas}</h3>
          <ul>
            {perdidas.map((p) => (
              <li key={p}>{doServidor(p)}</li>
            ))}
          </ul>
        </section>
      ) : null}
      {decisoes.length === 0 ? <p className="lateral-nota">{t.escolhas.nenhuma}</p> : null}
      <ol className="decisoes">
        {vistas.map((d) => (
          <li key={d.id}>
            <button type="button" onClick={() => aoIr(d.id)} aria-label={`${t.escolhas.ir(tempo(d.de, t.geral.virgula))}: ${doServidor(d.motivo)}`}>
              <span className="decisao-tempo">{tempo(d.de, t.geral.virgula)}</span>
              <span className="decisao-tipo">{t.fita.trilhas[d.tipo] ?? d.tipo}</span>
              <Motivo decisao={d} />
            </button>
          </li>
        ))}
      </ol>
      {decisoes.length > vistas.length ? (
        <button type="button" className="discreto" onClick={() => setTodas(true)}>
          {t.escolhas.ver(decisoes.length)}
        </button>
      ) : null}
      {creditos.length > 0 ? <Creditos creditos={creditos} /> : null}
    </div>
  );
}

export function Creditos({ creditos, ajuda }: { creditos: string[]; ajuda?: string }) {
  const t = textosDoEstudio().escolhas;
  const [dito, setDito] = useState("");
  useEffect(() => {
    if (!dito) return;
    const espera = setTimeout(() => setDito(""), 4000);
    return () => clearTimeout(espera);
  }, [dito]);
  async function copiar() {
    try {
      await copiarTexto(creditos.join("\n"));
      setDito(t.copiados);
    } catch {
      setDito(t.naoCopiou);
    }
  }
  return (
    <section className="creditos">
      <h3>{t.creditos}</h3>
      {ajuda ? <p className="lateral-nota">{ajuda}</p> : null}
      <pre>{creditos.join("\n")}</pre>
      <button type="button" onClick={() => void copiar()}>
        {t.copiar}
      </button>
      <span role="status">{dito}</span>
    </section>
  );
}
