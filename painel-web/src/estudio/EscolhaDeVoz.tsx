import "./voz.css";
import { useCallback, useEffect, useId, useRef, useState } from "react";
import { frase } from "../frase";
import * as api from "./api";
import { BotaoDeArquivo } from "./Arquivos";
import { Icone } from "./campos";
import { aceita, comAjuste, doPapel, valorDe } from "./formulario";
import { no, textosDoEstudio } from "./textos";
import type { Ajuste, Skill } from "./tipos";
import type { Envios } from "./useEnvios";
import { useLeitura } from "./useLeitura";
import type { Estado } from "./useProjeto";

const NARRACAO = "narracao"; // a entrada que recebe a gravação da pessoa

/** Os ajustes que escolhem uma voz: a da narração (`voz`) e as outras, como a dos personagens (`voz_…`). */
export const eDeVoz = (ajuste: Ajuste) => ajuste.tipo === "escolha" && (ajuste.id === "voz" || ajuste.id.startsWith("voz_"));

/** Toca uma amostra de cada vez. `chave` é a voz; `buscar` traz o som, que pode ainda estar sendo gerado. */
function useOuvir() {
  const [agora, setAgora] = useState<{ chave: string; fase: "gerando" | "tocando" } | null>(null);
  const [recado, setRecado] = useState<{ texto: string; erro: boolean } | null>(null);
  const limpar = useRef(() => {});

  const parar = useCallback(() => {
    limpar.current();
    limpar.current = () => {};
    setAgora(null);
  }, []);
  useEffect(() => () => limpar.current(), []);

  const ouvir = useCallback(
    async (chave: string, buscar: (parar: AbortSignal) => Promise<Blob>) => {
      parar();
      setRecado(null);
      const pedido = new AbortController();
      const som = new Audio();
      let url = "";
      limpar.current = () => {
        pedido.abort();
        som.pause();
        if (url) URL.revokeObjectURL(url);
      };
      setAgora({ chave, fase: "gerando" });
      try {
        const veio = await buscar(pedido.signal);
        if (pedido.signal.aborted) return;
        url = URL.createObjectURL(veio);
        som.src = url;
        som.onended = parar;
        await som.play();
        if (!pedido.signal.aborted) setAgora({ chave, fase: "tocando" });
      } catch (x) {
        if (pedido.signal.aborted) return;
        parar();
        // O navegador só toca logo depois de um clique, e a primeira amostra pode ter demorado mais que isso.
        const deNovo = x instanceof DOMException && x.name === "NotAllowedError";
        setRecado(deNovo ? { texto: textosDoEstudio().voz.deNovo, erro: false } : { texto: frase(x), erro: true });
      }
    },
    [parar],
  );
  return { agora, recado, ouvir, parar };
}

interface Props {
  ajuste: Ajuste;
  estado: Estado;
  skill: Skill;
  envios: Envios;
}

/** Quem narra: a gravação da pessoa primeiro, e as vozes do computador, cada uma com o botão de ouvir. */
export function EscolhaDeVoz({ ajuste, estado, skill, envios }: Props) {
  const t = textosDoEstudio().voz;
  const id = useId();
  const projeto = estado.projeto!;
  const { preset, ajustes, materiais, idioma } = projeto;
  const { dados, erro } = useLeitura(() => api.lerVozes("pt")); // os ajustes trazem as vozes em português
  const { agora, recado, ouvir, parar } = useOuvir();

  const entrada = ajuste.id === "voz" ? skill.entradas.find((e) => e.papel === NARRACAO && e.tipos.includes("audio")) : undefined;
  const gravada = entrada ? doPapel(materiais, NARRACAO)[0] : undefined;
  const enviando = envios.envios.some((e) => e.papel === NARRACAO && e.fase !== "recusado");
  const valor = String(valorDe(skill, preset, ajustes, ajuste));
  const eVoz = (opcao: string) => dados?.vozes.some((v) => v.id === opcao) ?? false;
  // O que não é uma voz do computador vem antes delas.
  const opcoes = [...(ajuste.opcoes ?? [])].sort((a, b) => Number(eVoz(a.id)) - Number(eVoz(b.id)));

  const botaoDeOuvir = (chave: string, nome: string, buscar: (parar: AbortSignal) => Promise<Blob>) => {
    const esta = agora?.chave === chave;
    return (
      <button
        type="button"
        className="discreto so-icone voz-ouvir"
        aria-label={esta ? t.parar(nome) : t.ouvir(nome)}
        title={esta ? t.parar(nome) : t.ouvir(nome)}
        data-gerando={(esta && agora.fase === "gerando") || undefined}
        onClick={() => (esta ? parar() : void ouvir(chave, buscar))}
      >
        <Icone nome={esta ? "pausar" : "tocar"} />
      </button>
    );
  };
  const tocando = agora ? (agora.chave === NARRACAO ? t.propria : no(opcoes.find((o) => o.id === agora.chave)?.nome)) : "";

  return (
    <fieldset className="vozes" aria-describedby={ajuste.ajuda ? `${id}-ajuda` : undefined}>
      <legend>{no(ajuste.nome)}</legend>
      {ajuste.ajuda ? (
        <p className="controle-ajuda" id={`${id}-ajuda`}>
          {no(ajuste.ajuda)}
        </p>
      ) : null}
      {entrada ? (
        <div className="voz-propria" data-valendo={gravada ? true : undefined}>
          <div>
            <p className="voz-propria-nome">
              <strong>{t.propria}</strong> <span>{t.recomendada}</span>
            </p>
            <p className="controle-ajuda">{gravada ? t.valendo(gravada.nome) : t.propriaTexto}</p>
          </div>
          {gravada ? (
            gravada.tipo === "audio" ? botaoDeOuvir(NARRACAO, t.propria, (sinal) => api.somDoProjeto(gravada.url, sinal)) : null
          ) : (
            <BotaoDeArquivo
              rotulo={t.enviar}
              aceita={aceita(["audio"])}
              icone="enviar"
              desligado={estado.ocupado || enviando}
              aoEscolher={(novos) => envios.enviar(novos, skill.entradas, materiais, { papel: NARRACAO })}
            />
          )}
        </div>
      ) : null}
      {entrada ? <p className="vozes-ou">{t.computador}</p> : null}
      <ul>
        {opcoes.map((o) => (
          <li key={o.id}>
            <label>
              <input
                type="radio"
                name={id}
                value={o.id}
                checked={o.id === valor}
                disabled={!!gravada}
                onChange={() => estado.preferir({ ajustes: comAjuste(skill, preset, ajustes, ajuste, o.id) })}
              />
              <span>{no(o.nome)}</span>
            </label>
            {eVoz(o.id) ? botaoDeOuvir(o.id, no(o.nome), (sinal) => api.amostraDaVoz(o.id, idioma, sinal)) : null}
          </li>
        ))}
      </ul>
      <p role="status" className="controle-ajuda">
        {agora ? (agora.fase === "gerando" ? t.gerando : t.tocando(tocando)) : recado && !recado.erro ? recado.texto : ""}
      </p>
      <p role="alert" className="vozes-erro">
        {recado?.erro ? recado.texto : erro}
      </p>
      {dados?.instalar && ajuste.id === "voz" && !gravada ? (
        <p className="controle-ajuda">
          {t.instalar} <code>{dados.instalar}</code>
        </p>
      ) : null}
      {dados && ajuste.id === "voz" && !gravada ? <p className="controle-ajuda">{no(dados.regras)}</p> : null}
    </fieldset>
  );
}
