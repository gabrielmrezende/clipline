import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { pedir } from "../api";
import { frase } from "../frase";
import { lerIdioma } from "../textos";
import type { DoisIdiomas, Skill } from "./tipos";

/** Uma Skill de cortes, com os estilos que a pessoa pode escolher. */
interface SkillDeCortes {
  id: string;
  opcoes: { id: string; nome: string; estilo: string; quantos: number | null }[];
}

const noIdioma = (nome: DoisIdiomas) => nome[lerIdioma()] || nome.pt || nome.en || "";

/**
 * O estilo escolhido na página Criar, para os cortes de um vídeo longo: chega pelo endereço, em `?tipo=` e `?estilo=`. Sem
 * eles não pergunta nada ao servidor. Fica à parte de `estudio/api.ts` para o Início não carregar os textos da página Criar.
 */
export function useEstiloDosCortes() {
  const [busca, setBusca] = useSearchParams();
  const tipo = busca.get("tipo") ?? "";
  const [skill, setSkill] = useState<SkillDeCortes | null>(null);
  const [lendo, setLendo] = useState(!!tipo);
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => {
    if (!tipo) {
      setSkill(null);
      setLendo(false);
      return;
    }
    let vivo = true;
    setLendo(true);
    setErro(null);
    pedir<Skill[]>("/api/estudio/skills")
      .then((todas) => {
        if (!vivo) return;
        const achada = todas.find((s) => s.id === tipo && s.porta === "cortes");
        const estilos = achada?.estilos_dos_cortes ?? {};
        const opcoes = (achada?.presets ?? [])
          .filter((p) => estilos[p.id])
          .map((p) => ({
            id: p.id,
            nome: noIdioma(p.nome),
            estilo: estilos[p.id],
            quantos: typeof p.valores.quantos === "number" ? p.valores.quantos : null,
          }));
        setSkill(opcoes.length > 0 ? { id: tipo, opcoes } : null);
      })
      .catch((x) => vivo && setErro(frase(x)))
      .finally(() => vivo && setLendo(false));
    return () => {
      vivo = false;
    };
  }, [tipo]);

  const atual = skill?.opcoes.find((o) => o.id === busca.get("estilo"));
  return {
    skill,
    lendo,
    erro,
    /** O estilo pronto marcado; vazio, o do canal. */
    preset: atual?.id ?? "",
    /** O que vai no pedido. */
    estilo: atual?.estilo ?? "",
    /** Quantos cortes este estilo pronto sugere. */
    quantos: atual?.quantos ?? null,
    escolher: (preset: string) => setBusca({ tipo, estilo: preset }, { replace: true }),
  };
}
