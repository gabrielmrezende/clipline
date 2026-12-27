import "./projeto.css";
import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { frase } from "../frase";
import * as api from "./api";
import { Ajustar } from "./Ajustar";
import { Aproveitar } from "./Aproveitar";
import { Icone } from "./campos";
import { Exportar } from "./Exportar";
import { nomePeloMaterial } from "./formulario";
import { Preparar } from "./Preparar";
import { textosDoEstudio } from "./textos";
import { useEnvios } from "./useEnvios";
import { useLeitura } from "./useLeitura";
import { andando, Estado, useProjeto } from "./useProjeto";
import { Versoes } from "./Versoes";

const PARTES = ["arquivos", "ajustar", "versoes", "exportar"] as const;
export type Parte = (typeof PARTES)[number];

export function TelaDoProjeto() {
  const { id = "" } = useParams();
  return <Projeto key={id} id={id} />;
}

function Projeto({ id }: { id: string }) {
  const t = textosDoEstudio();
  const estado = useProjeto(id);
  const { projeto, falta } = estado;
  const envios = useEnvios(id, estado.receber);
  const { dados: skills, erro: erroDasSkills, ler: lerSkills } = useLeitura(api.lerSkills);
  const { dados: opcoes } = useLeitura(api.lerOpcoes);
  const [busca, setBusca] = useSearchParams();
  const local = useLocation();
  const [aproveitando, setAproveitando] = useState(false);
  const sobraram = (local.state as { sobraram?: string[] } | null)?.sobraram ?? [];

  const pedida = PARTES.find((p) => p === busca.get("parte")) ?? "arquivos";
  // Sem proposta não há o que ajustar, comparar nem exportar: a tela fica nos arquivos.
  const parte: Parte = projeto && !projeto.linha ? "arquivos" : pedida;
  const ir = (nova: Parte) => {
    setBusca(nova === "arquivos" ? {} : { parte: nova });
    window.scrollTo?.(0, 0);
  };

  // Quem pediu a montagem em Arquivos e estilo vai para o resultado quando ela acaba.
  const fazia = useRef<string | null>(null);
  const trabalho = projeto?.trabalho ?? null;
  useEffect(() => {
    if (andando(trabalho)) {
      fazia.current = trabalho?.faz ?? null;
      return;
    }
    const era = fazia.current;
    fazia.current = null;
    if (era && trabalho?.estado === "pronto" && (era === "escolher" || (parte === "arquivos" && era !== "versoes"))) ir("ajustar");
  });

  // O vídeo nasce com o nome do tipo. Com o primeiro arquivo, ganha o nome dele, se a pessoa ainda não deu outro.
  const tinhaArquivos = useRef<boolean | null>(null);
  const semNome = projeto && skills?.some((s) => s.id === projeto.skill && Object.values(s.nome).includes(projeto.nome));
  useEffect(() => {
    if (!projeto) return;
    const tem = projeto.materiais.length > 0;
    if (tinhaArquivos.current === false && tem && semNome) {
      const novo = nomePeloMaterial(projeto.materiais[0]);
      if (novo) estado.preferir({ nome: novo });
    }
    tinhaArquivos.current = tem;
  });

  if (falta && !projeto) {
    return (
      <main className="coluna">
        <h1>{falta.status === 404 ? t.projeto.naoAchei : falta.detail}</h1>
        {falta.status === 404 ? <p>{t.projeto.naoAcheiTexto}</p> : null}
        <p className="linha-de-acoes">
          <Link to="/criar">{t.projeto.voltar}</Link>
          {falta.status === 404 ? null : (
            <button type="button" onClick={() => void estado.ler()}>
              {t.geral.tentar}
            </button>
          )}
        </p>
      </main>
    );
  }
  if (!projeto || (!skills && !erroDasSkills)) {
    return (
      <main className="projeto projeto-carregando">
        <p className="so-leitor" role="status">
          {t.geral.carregando}
        </p>
        <div className="palco" aria-hidden="true">
          <div className="palco-quadro" style={{ "--proporcao": 9 / 16 } as React.CSSProperties} />
        </div>
      </main>
    );
  }
  const skill = skills?.find((s) => s.id === projeto.skill) ?? null;

  return (
    <main className="projeto" data-parte={parte}>
      <Barra estado={estado} parte={parte} aoIr={ir} aoAproveitar={skill ? () => setAproveitando(true) : null} />
      <Recados estado={estado} semTipo={!skill} sobraram={sobraram} />
      {parte === "ajustar" ? (
        <Ajustar estado={estado} opcoes={opcoes} aoExportar={() => ir("exportar")} />
      ) : parte === "versoes" && skill ? (
        <Versoes estado={estado} skill={skill} maximo={opcoes?.versoes ?? 3} />
      ) : parte === "exportar" ? (
        <Exportar estado={estado} aoAjustar={() => ir("ajustar")} aoAproveitar={skill ? () => setAproveitando(true) : null} />
      ) : (
        <Preparar estado={estado} skill={skill} envios={envios} agente={opcoes?.agente ?? null} aoMudarEstilos={() => void lerSkills()} />
      )}
      {aproveitando && skills ? (
        <Aproveitar projeto={projeto} skills={skills} aoFechar={() => setAproveitando(false)} />
      ) : null}
    </main>
  );
}

/** O que a pessoa precisa saber em qualquer parte: um pedido recusado, o tipo de vídeo que saiu, o que não entrou. */
function Recados({ estado, semTipo, sobraram }: { estado: Estado; semTipo: boolean; sobraram: string[] }) {
  const t = textosDoEstudio();
  return (
    <>
      <div role="alert" className="recados">
        {estado.erro ? (
          <p className="recado recado-erro">
            <span>{estado.erro}</span>
            <button type="button" className="so-icone" aria-label={t.geral.fechar} onClick={estado.esquecerErro}>
              <Icone nome="fechar" />
            </button>
          </p>
        ) : null}
      </div>
      {semTipo ? <p className="recado">{t.projeto.semTipo}</p> : null}
      {sobraram.length > 0 ? <p className="recado">{t.aproveitar.sobraram(sobraram.join(", "))}</p> : null}
    </>
  );
}

interface PropsDaBarra {
  estado: Estado;
  parte: Parte;
  aoIr: (parte: Parte) => void;
  aoAproveitar: (() => void) | null;
}

function Barra({ estado, parte, aoIr, aoAproveitar }: PropsDaBarra) {
  const t = textosDoEstudio();
  const projeto = estado.projeto!;
  const [nome, setNome] = useState<string | null>(null);
  const semProposta = !projeto.linha;
  // Numa tela estreita as partes correm de lado: a que está aberta aparece inteira.
  const partes = useRef<HTMLElement>(null);
  useEffect(() => {
    partes.current?.querySelector("[aria-current]")?.scrollIntoView?.({ block: "nearest", inline: "nearest" });
  }, [parte]);

  function guardarNome() {
    const novo = nome?.trim();
    setNome(null);
    if (novo && novo !== projeto.nome) estado.preferir({ nome: novo });
  }

  return (
    <div className="barra">
      <Link to="/criar" className="barra-voltar" aria-label={t.projeto.voltar}>
        <Icone nome="voltar" />
      </Link>
      <h1 className="so-leitor">{projeto.nome}</h1>
      <div className="barra-nome">
        {/* O espelho dá ao campo a largura do texto. */}
        <span aria-hidden="true">{nome ?? projeto.nome}</span>
        <input
          type="text"
          aria-label={t.projeto.nome}
          maxLength={80}
          value={nome ?? projeto.nome}
          disabled={estado.ocupado}
          onChange={(e) => setNome(e.target.value)}
          onBlur={guardarNome}
          onKeyDown={(e) => {
            if (e.key === "Enter") e.currentTarget.blur();
            if (e.key === "Escape") setNome(null);
          }}
        />
      </div>
      <nav className="barra-partes" ref={partes} aria-label={t.projeto.rotuloDosPassos}>
        {PARTES.map((p) => (
          <button
            key={p}
            type="button"
            aria-current={p === parte ? "page" : undefined}
            disabled={semProposta && p !== "arquivos"}
            title={semProposta && p !== "arquivos" ? t.projeto.semProposta : undefined}
            onFocus={(e) => e.currentTarget.scrollIntoView?.({ block: "nearest", inline: "nearest" })}
            onClick={() => aoIr(p)}
          >
            {t.projeto.passos[p]}
          </button>
        ))}
      </nav>
      <span className="barra-salvo" role="status">
        {estado.salvando ? t.projeto.salvando : ""}
      </span>
      <Menu estado={estado} aoAproveitar={aoAproveitar} />
    </div>
  );
}

function Menu({ estado, aoAproveitar }: { estado: Estado; aoAproveitar: (() => void) | null }) {
  const t = textosDoEstudio();
  const navegar = useNavigate();
  const projeto = estado.projeto!;
  const [aberto, setAberto] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const caixa = useRef<HTMLDivElement>(null);
  const botao = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!aberto) return;
    caixa.current?.querySelector<HTMLButtonElement>("[role=menuitem]:not(:disabled)")?.focus();
    const fora = (e: PointerEvent) => {
      if (!caixa.current?.contains(e.target as Node)) setAberto(false);
    };
    document.addEventListener("pointerdown", fora);
    return () => document.removeEventListener("pointerdown", fora);
  }, [aberto]);

  function teclas(e: React.KeyboardEvent) {
    if (!aberto) return;
    const itens = Array.from(caixa.current?.querySelectorAll<HTMLButtonElement>("[role=menuitem]:not(:disabled)") ?? []);
    const agora = itens.indexOf(document.activeElement as HTMLButtonElement);
    if (e.key === "Escape" || e.key === "Tab") {
      setAberto(false);
      if (e.key === "Escape") botao.current?.focus();
    } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      itens[(agora + (e.key === "ArrowDown" ? 1 : -1) + itens.length) % itens.length]?.focus();
    }
  }
  const escolher = (acao: () => void) => () => {
    setAberto(false);
    botao.current?.focus();
    acao();
  };
  async function apagar() {
    try {
      const { voltar } = await api.apagarProjeto(projeto.id);
      navegar("/criar", { state: { apagado: { nome: projeto.nome, voltar } } });
    } catch (x) {
      setErro(frase(x));
    }
  }

  return (
    <div className="menu" ref={caixa} onKeyDown={teclas}>
      <button
        ref={botao}
        type="button"
        className="discreto so-icone"
        aria-haspopup="menu"
        aria-expanded={aberto}
        aria-label={t.geral.maisAcoes(projeto.nome)}
        onClick={() => setAberto((a) => !a)}
      >
        <Icone nome="pontos" />
      </button>
      {aberto ? (
        <div className="menu-lista" role="menu">
          {projeto.linha ? (
            <button type="button" role="menuitem" disabled={estado.ocupado} onClick={escolher(() => void estado.fazer("outra"))}>
              {t.projeto.outraProposta}
            </button>
          ) : null}
          {aoAproveitar && projeto.materiais.length > 0 ? (
            <button type="button" role="menuitem" onClick={escolher(aoAproveitar)}>
              {t.projeto.outroTipo}
            </button>
          ) : null}
          <button type="button" role="menuitem" className="menu-apagar" disabled={estado.ocupado} onClick={escolher(() => void apagar())}>
            {t.projeto.apagar}
          </button>
        </div>
      ) : null}
      {erro ? (
        <p role="alert" className="recado recado-erro menu-erro">
          {erro}
        </p>
      ) : null}
    </div>
  );
}
