import "./criar.css";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { frase } from "../frase";
import * as api from "./api";
import { Aprendido } from "./Aprendido";
import { coresDosEstilos, letraSobre } from "./formulario";
import { MeusVideos } from "./MeusVideos";
import { SimNao } from "./campos";
import { idiomaDoPainel, no, textosDoEstudio } from "./textos";
import type { Entrada, Skill, TipoDeEntrada } from "./tipos";
import { useLeitura } from "./useLeitura";

/** Dá para fazer com isso: uma entrada obrigatória aceita o tipo; sem nenhuma obrigatória, qualquer uma serve. */
export function serveCom(skill: Skill, tipo: TipoDeEntrada | ""): boolean {
  if (!tipo) return true;
  const obrigatorias = skill.entradas.filter((e) => e.minimo > 0);
  return (obrigatorias.length > 0 ? obrigatorias : skill.entradas).some((e) => e.tipos.includes(tipo));
}

const TIPOS: TipoDeEntrada[] = ["video", "imagem", "audio", "texto"];

export function Criar() {
  const t = textosDoEstudio();
  const { dados: skills, erro, ler, setDados } = useLeitura(api.lerSkills);
  return (
    <main className="criar">
      <Biblioteca skills={skills} erro={erro} aoTentar={ler} aoMudar={setDados} />
      <MeusVideos skills={skills} />
      <p className="so-leitor" role="status">
        {!skills && !erro ? t.geral.carregando : ""}
      </p>
    </main>
  );
}

interface PropsDaBiblioteca {
  skills: Skill[] | null;
  erro: string | null;
  aoTentar: () => void;
  aoMudar: (skills: Skill[]) => void;
}

export function Biblioteca({ skills, erro, aoTentar, aoMudar }: PropsDaBiblioteca) {
  const t = textosDoEstudio();
  const id = useId();
  const [tenho, setTenho] = useState<TipoDeEntrada | "">("");
  // Quem clicou num tipo de vídeo no Início chega com ele já aberto, no alto da lista.
  const pedida = useSearchParams()[0].get("tipo");
  const [escolhida, setEscolhida] = useState<string | null>(pedida);
  const filtros = useMemo(() => TIPOS.filter((tipo) => skills?.some((s) => serveCom(s, tipo))), [skills]);
  const vistas = (skills?.filter((s) => serveCom(s, tenho)) ?? []).sort((a, b) => Number(b.id === pedida) - Number(a.id === pedida));
  const atual = vistas.find((s) => s.id === escolhida) ?? vistas[0];

  return (
    <section className="escolher" aria-labelledby={`${id}-titulo`}>
      <div className="escolher-dentro" style={{ "--linhas": Math.max(1, vistas.length) } as React.CSSProperties}>
        <h1 id={`${id}-titulo`}>{t.biblioteca.titulo}</h1>
        <p className="escolher-sub">{t.biblioteca.sub}</p>
        {erro ? (
          <p role="alert" className="escolher-erro">
            {erro}{" "}
            <button type="button" onClick={aoTentar}>
              {t.geral.tentar}
            </button>
          </p>
        ) : null}
        {skills && skills.length > 1 && filtros.length > 1 ? (
          <fieldset className="tenho">
            <legend>{t.biblioteca.tenho}</legend>
            {(["", ...filtros] as const).map((tipo) => (
              <label key={tipo}>
                <input type="radio" name={`${id}-tenho`} checked={tenho === tipo} onChange={() => setTenho(tipo)} />
                <span>{tipo ? t.biblioteca.tipos[tipo] : t.biblioteca.tudo}</span>
              </label>
            ))}
          </fieldset>
        ) : null}
        {skills?.length === 0 ? <p className="escolher-sub">{t.biblioteca.vazia}</p> : null}
        {!skills && !erro ? <CardapioVazio /> : null}
        {vistas.length > 0 ? (
          // A ficha é filha da linha escolhida: no celular ela abre ali mesmo, e no computador vai para o lado.
          <div className="cardapio" role="radiogroup" aria-labelledby={`${id}-titulo`}>
            {vistas.map((skill) => (
              <div key={skill.id} className="prato">
                <label>
                  <input
                    type="radio"
                    name={`${id}-tipo`}
                    checked={skill === atual}
                    onChange={() => setEscolhida(skill.id)}
                    aria-describedby={`${id}-${skill.id}`}
                  />
                  {skill.miniatura ? <img className="prato-foto" src={api.miniatura(skill.id, 1, idiomaDoPainel())} alt="" loading="lazy" /> : null}
                  <span className="prato-nome">{no(skill.nome)}</span>
                  <span className="prato-pede" id={`${id}-${skill.id}`}>
                    {resumoDaEntrada(skill)}
                  </span>
                  <span className="prato-tipo">{t.biblioteca.categorias[skill.categoria] ?? skill.categoria}</span>
                </label>
                {skill === atual ? (
                  <Ficha
                    key={skill.id}
                    skill={skill}
                    aoReler={aoTentar}
                    aoEsquecer={() => skills && aoMudar(skills.map((s) => (s === skill ? { ...s, costume: {} } : s)))}
                  />
                ) : null}
              </div>
            ))}
          </div>
        ) : null}
      </div>
    </section>
  );
}

function CardapioVazio() {
  return (
    <div className="cardapio cardapio-vazio" aria-hidden="true">
      {[62, 48, 55, 40].map((largura) => (
        <span key={largura} style={{ width: `${largura}%` }} />
      ))}
    </div>
  );
}

const quanto = (e: Entrada) => textosDoEstudio().biblioteca.quantidade(e.minimo, e.maximo);

/** "Vídeo com fala" ou "Vídeo com fala e Música": o que é obrigatório; sem nada obrigatório, o que serve. */
export function resumoDaEntrada(skill: Skill): string {
  const obrigatorias = skill.entradas.filter((e) => e.minimo > 0);
  const nomes = (obrigatorias.length > 0 ? obrigatorias : skill.entradas.slice(0, 2)).map((e) => no(e.nome));
  return nomes.join(", ");
}

const DA_CENA_MS = 1100;

/** O retrato do tipo de vídeo: a miniatura da Skill ou, sem ela, os estilos prontos, cada um na sua cor. */
function Retrato({ skill }: { skill: Skill }) {
  const [semImagem, setSemImagem] = useState(!skill.miniatura);
  const cores = coresDosEstilos(skill);
  const quantas = Math.max(1, skill.momentos ?? 1);
  const [cena, setCena] = useState(1);
  const [tocando, setTocando] = useState(quantas > 1);
  // Passa as cenas uma vez ao abrir e volta à primeira; apontar para o retrato passa de novo.
  useEffect(() => {
    if (!tocando || window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;
    const espera = setTimeout(() => {
      setCena(cena < quantas ? cena + 1 : 1);
      if (cena >= quantas) setTocando(false);
    }, DA_CENA_MS);
    return () => clearTimeout(espera);
  }, [cena, quantas, tocando]);
  return (
    <div className="retrato" aria-hidden="true" onPointerEnter={() => quantas > 1 && setTocando(true)}>
      {semImagem ? (
        <ul>
          {skill.presets.map((p) => (
            <li key={p.id}>
              <span style={cores ? { background: cores[p.id], color: letraSobre(cores[p.id]) } : undefined}>{no(p.nome)}</span>
            </li>
          ))}
        </ul>
      ) : (
        Array.from({ length: quantas }, (_, n) => (
          <img
            key={n}
            src={api.miniatura(skill.id, n + 1, idiomaDoPainel())}
            alt=""
            data-visivel={n + 1 === cena || undefined}
            onError={() => n === 0 && setSemImagem(true)}
          />
        ))
      )}
    </div>
  );
}

function Ficha({ skill, aoEsquecer, aoReler }: { skill: Skill; aoEsquecer: () => void; aoReler: () => void }) {
  const t = textosDoEstudio();
  const navegar = useNavigate();
  const [ocupado, setOcupado] = useState(false);
  const [aviso, setAviso] = useState<string | null>(null);
  const botao = useRef<HTMLButtonElement>(null);
  const vivo = useRef(true);
  useEffect(() => {
    vivo.current = true;
    return () => {
      vivo.current = false;
    };
  }, []);
  const { costume } = skill;
  const temCostume = !!(costume.preset || costume.formato || Object.keys(costume.ajustes ?? {}).length > 0);
  const estiloDeCostume = skill.presets.find((p) => p.id === costume.preset);

  async function comecar() {
    if (skill.porta === "cortes") {
      navegar(`/?tipo=${encodeURIComponent(skill.id)}&estilo=${encodeURIComponent(costume.preset ?? skill.presets[0]?.id ?? "")}`);
      return;
    }
    setOcupado(true);
    setAviso(null);
    try {
      const novo = await api.criarProjeto({
        skill: skill.id,
        nome: no(skill.nome),
        preset: costume.preset ?? "",
        formato: costume.formato ?? "",
        ajustes: costume.ajustes ?? {},
      });
      navegar(`/criar/${encodeURIComponent(novo.id)}`);
      window.scrollTo?.(0, 0);
    } catch (x) {
      if (!vivo.current) return;
      setAviso(frase(x));
      setOcupado(false);
    }
  }

  async function aprender(sim: boolean) {
    try {
      await api.aprender(sim);
      aoReler();
    } catch (x) {
      if (vivo.current) setAviso(frase(x));
    }
  }

  async function esquecer() {
    try {
      await api.esquecerCostume(skill.id);
      aoEsquecer();
      if (!vivo.current) return;
      setAviso(t.biblioteca.esquecido);
      botao.current?.focus(); // o botão clicado some com a lista
    } catch (x) {
      if (vivo.current) setAviso(frase(x));
    }
  }

  return (
    <div className="ficha">
      <Retrato skill={skill} />
      <div className="ficha-texto">
        <p className="ficha-descricao">{no(skill.descricao)}</p>
        <dl>
          <dt>{t.biblioteca.manda}</dt>
          <dd>
            <ul>
              {skill.entradas.map((e) => (
                <li key={e.papel}>
                  {no(e.nome)} <span>{quanto(e) === "1" ? "" : quanto(e)}</span>
                </li>
              ))}
            </ul>
          </dd>
          <dt>{t.biblioteca.recebe}</dt>
          <dd>{no(skill.resultado)}</dd>
          <dt>{t.biblioteca.estilos}</dt>
          <dd>{skill.presets.map((p) => no(p.nome)).join(", ")}</dd>
        </dl>
        <div className="ficha-acoes">
          <button ref={botao} type="button" className="amarelo" disabled={ocupado} onClick={() => void comecar()}>
            {ocupado ? t.biblioteca.criando : skill.porta === "cortes" ? t.biblioteca.cortes : t.biblioteca.comecar}
          </button>
        </div>
        {skill.porta === "cortes" ? <p className="ficha-nota">{t.biblioteca.cortesTexto}</p> : null}
        {temCostume ? (
          <div className="aprendido">
            <p className="ficha-nota">{t.biblioteca.costume(estiloDeCostume ? no(estiloDeCostume.nome) : "")}</p>
            <Aprendido skill={skill} aoApagar={esquecer} />
          </div>
        ) : null}
        {skill.porta === "cortes" ? null : (
          <SimNao nome={t.biblioteca.aprender} ajuda={t.biblioteca.aprenderTexto} valor={skill.aprende !== false} aoMudar={(sim) => void aprender(sim)} />
        )}
        <p role="status" className="ficha-nota">
          {aviso}
        </p>
      </div>
    </div>
  );
}
