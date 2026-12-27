import { FormEvent, useId, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Dialogo } from "../componentes/Dialogo";
import { frase } from "../frase";
import * as api from "./api";
import { no, textosDoEstudio } from "./textos";
import type { Projeto, Skill } from "./tipos";

/** As que combinam com esta vêm na frente, na ordem da Skill. A que não cria projeto aqui fica de fora. */
export function paraAproveitar(atual: string, skills: Skill[]): { combinam: Skill[]; outras: Skill[] } {
  const servem = skills.filter((s) => s.id !== atual && !s.porta);
  const ordem = skills.find((s) => s.id === atual)?.combina_com ?? [];
  const combinam = ordem.flatMap((id) => servem.filter((s) => s.id === id));
  return { combinam, outras: servem.filter((s) => !combinam.includes(s)) };
}

export function Aproveitar({ projeto, skills, aoFechar }: { projeto: Projeto; skills: Skill[]; aoFechar: () => void }) {
  const t = textosDoEstudio();
  const id = useId();
  const navegar = useNavigate();
  const { combinam, outras } = paraAproveitar(projeto.skill, skills);
  // Sem outra Skill, dá para fazer outro vídeo da mesma.
  const lista = [...combinam, ...outras, ...skills.filter((s) => s.id === projeto.skill)];
  const [usar, setUsar] = useState<"material" | "video">("material");
  const [para, setPara] = useState(lista[0]?.id ?? "");
  const [ocupado, setOcupado] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  async function criar(e: FormEvent) {
    e.preventDefault();
    setOcupado(true);
    setErro(null);
    try {
      const novo = await api.aproveitar(projeto.id, { skill: para, usar, nome: "", preset: "" });
      aoFechar();
      navegar(`/criar/${encodeURIComponent(novo.id)}`, { state: { sobraram: novo.sobraram } });
      window.scrollTo?.(0, 0);
    } catch (x) {
      setErro(frase(x));
      setOcupado(false);
    }
  }

  return (
    <Dialogo tituloId={`${id}-titulo`} aoFechar={aoFechar} className="aproveitar">
      <form onSubmit={(e) => void criar(e)}>
        <h2 id={`${id}-titulo`} className="dialogo-titulo">
          {t.aproveitar.titulo}
        </h2>
        {projeto.video ? (
          <fieldset className="aproveitar-com">
            <legend>{t.aproveitar.com}</legend>
            {(["material", "video"] as const).map((com) => (
              <label key={com}>
                <input type="radio" name={`${id}-com`} checked={usar === com} onChange={() => setUsar(com)} />
                <span>
                  <strong>{t.aproveitar[com]}</strong>
                  <span>{com === "video" ? t.aproveitar.videoTexto : t.aproveitar.materialTexto}</span>
                </span>
              </label>
            ))}
          </fieldset>
        ) : null}
        <fieldset className="aproveitar-tipo">
          <legend>{t.aproveitar.tipo}</legend>
          {lista.map((s) => (
            <label key={s.id}>
              <input type="radio" name={`${id}-tipo`} checked={para === s.id} onChange={() => setPara(s.id)} />
              <span>
                <strong>{no(s.nome)}</strong> {combinam.includes(s) ? <em>{t.aproveitar.combina}</em> : null}
                <span>{no(s.descricao)}</span>
              </span>
            </label>
          ))}
        </fieldset>
        <p role="alert" className="mensagem-erro">
          {erro}
        </p>
        <div className="dialogo-acoes">
          <button type="button" onClick={aoFechar}>
            {t.geral.cancelar}
          </button>
          <button type="submit" disabled={ocupado || !para}>
            {t.aproveitar.criar}
          </button>
        </div>
      </form>
    </Dialogo>
  );
}
