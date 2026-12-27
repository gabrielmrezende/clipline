import { useCallback, useRef, useState } from "react";
import { ErroApi } from "../api";
import { frase } from "../frase";
import * as api from "./api";
import { repartir } from "./formulario";
import { textosDoEstudio } from "./textos";
import type { Entrada, Material, Projeto } from "./tipos";

export interface EnvioNaTela {
  chave: number;
  nome: string;
  papel: string | null;
  /** O arquivo que ele vai substituir. */
  noLugarDe?: string;
  fase: "esperando" | "enviando" | "conferindo" | "recusado";
  parte: number;
  erro?: string;
}

let proxima = 0;

/** Os envios deste vídeo, um de cada vez. Um arquivo recusado fica na lista com o motivo, e os outros seguem. */
export function useEnvios(id: string, receber: (projeto: Projeto) => void) {
  const [envios, setEnvios] = useState<EnvioNaTela[]>([]);
  const fila = useRef<Promise<void>>(Promise.resolve());
  const controles = useRef(new Map<number, AbortController>());

  const mudar = useCallback(
    (chave: number, campos: Partial<EnvioNaTela>) =>
      setEnvios((lista) => lista.map((e) => (e.chave === chave ? { ...e, ...campos } : e))),
    [],
  );
  const tirar = useCallback((chave: number) => {
    controles.current.get(chave)?.abort();
    controles.current.delete(chave);
    setEnvios((lista) => lista.filter((e) => e.chave !== chave));
  }, []);

  const enviar = useCallback(
    (arquivos: File[], entradas: Entrada[], materiais: Material[], para: { papel?: string; noLugarDe?: string } = {}) => {
      const lugares = para.noLugarDe
        ? arquivos.slice(0, 1).map((arquivo) => ({ arquivo, papel: para.papel ?? null }))
        : repartir(entradas, materiais, arquivos, para.papel);
      const novos = lugares.map(({ arquivo, papel }) => {
        const chave = (proxima += 1);
        const semLugar = papel === null;
        const envio: EnvioNaTela = {
          chave, nome: arquivo.name, papel, noLugarDe: para.noLugarDe, parte: 0,
          fase: semLugar ? "recusado" : "esperando",
          erro: semLugar ? textosDoEstudio().arquivos.semLugar : undefined,
        };
        if (papel === null) return envio;
        const controle = new AbortController();
        controles.current.set(chave, controle);
        fila.current = fila.current.then(async () => {
          if (controle.signal.aborted) return;
          mudar(chave, { fase: "enviando" });
          try {
            const projeto = await api.enviarArquivo(id, {
              arquivo, papel, noLugarDe: para.noLugarDe, parar: controle.signal,
              aoAndar: (parte) => mudar(chave, { parte, fase: parte >= 1 ? "conferindo" : "enviando" }),
            });
            receber(projeto);
            tirar(chave);
          } catch (x) {
            if (x instanceof DOMException) return; // a pessoa parou: já saiu da lista
            mudar(chave, { fase: "recusado", erro: x instanceof ErroApi ? x.detail : frase(x) });
          }
        });
        return envio;
      });
      // Os avisos antigos saem quando a pessoa tenta de novo.
      setEnvios((lista) => [...lista.filter((e) => e.fase !== "recusado"), ...novos]);
    },
    [id, mudar, receber, tirar],
  );

  return { envios, enviar, tirar };
}

export type Envios = ReturnType<typeof useEnvios>;
