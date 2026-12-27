import { useState } from "react";
import { emPorcento } from "./CampoDoAjuste";
import { comVirgula } from "./campos";
import { no, textosDoEstudio } from "./textos";
import type { Ajuste, Skill, Valor } from "./tipos";

/** O valor de um ajuste como a pessoa o vê no controle dele. */
function escrito(ajuste: Ajuste, valor: Valor): string {
  const t = textosDoEstudio().biblioteca;
  if (typeof valor === "boolean") return valor ? t.ligado : t.desligado;
  if (Array.isArray(valor)) return valor.join(", ");
  if (ajuste.tipo === "escolha") return no(ajuste.opcoes?.find((o) => o.id === valor)?.nome) || String(valor);
  if (typeof valor !== "number") return valor;
  if (emPorcento(ajuste)) return `${Math.round(valor * 100)}%`;
  const casas = Number.isInteger(valor) ? 0 : (String(valor).split(".")[1] ?? "").length;
  return `${comVirgula(valor, casas)}${ajuste.unidade ? ` ${ajuste.unidade}` : ""}`;
}

/** O que os últimos vídeos ensinaram sobre esta Skill, item por item, e o botão que apaga. */
export function Aprendido({ skill, aoApagar }: { skill: Skill; aoApagar: () => Promise<void> }) {
  const t = textosDoEstudio();
  const [apagando, setApagando] = useState(false);
  const { videos = 0, preset, formato, ajustes = {} } = skill.costume;
  const estilo = skill.presets.find((p) => p.id === preset);
  const linhas: { id: string; nome: string; valor: string; cor?: string }[] = [
    ...(estilo ? [{ id: "preset", nome: t.biblioteca.estilo, valor: no(estilo.nome) }] : []),
    ...(formato ? [{ id: "formato", nome: t.biblioteca.formato, valor: (t.preparo.formatos[formato] ?? [formato])[0] }] : []),
    ...skill.ajustes
      .filter((a) => ajustes[a.id] !== undefined)
      .map((a) => ({
        id: a.id,
        nome: no(a.nome),
        valor: escrito(a, ajustes[a.id]),
        cor: a.tipo === "cor" && ajustes[a.id] ? String(ajustes[a.id]) : undefined,
      })),
  ];

  async function apagar() {
    setApagando(true);
    await aoApagar();
    setApagando(false);
  }

  return (
    <details>
      <summary>{t.biblioteca.aprendido(videos)}</summary>
      <p className="ficha-nota">{t.biblioteca.aprendidoTexto}</p>
      <dl>
        {linhas.map((l) => (
          <div key={l.id}>
            <dt>{l.nome}</dt>
            <dd>
              {l.cor ? <span className="aprendido-cor" aria-hidden="true" style={{ background: l.cor }} /> : null}
              {l.valor}
            </dd>
          </div>
        ))}
      </dl>
      <button type="button" className="ligacao" disabled={apagando} onClick={() => void apagar()}>
        {apagando ? t.biblioteca.esquecendo : t.biblioteca.esquecer}
      </button>
    </details>
  );
}
