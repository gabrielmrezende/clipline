import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ErroApi } from "../api";
import { frase } from "../frase";
import * as api from "./api";
import { achar, comCampos } from "./linha";
import type { Campos, Linha, Mudanca, Projeto, Tarefa, Trabalho } from "./tipos";

export const ATIVOS = ["na fila", "fazendo", "parando"];
export const andando = (trabalho: Trabalho | null | undefined) => !!trabalho && ATIVOS.includes(trabalho.estado);

export const ESPERA_DO_ANDAMENTO_MS = 900;
/** Um ajuste contínuo (deslizar, escrever) vira uma mudança só, quando a mão para. */
export const ESPERA_DO_AJUSTE_MS = 260;
const ESPERA_DA_PREFERENCIA_MS = 500;

/** A linha com o que a pessoa acabou de mexer e o servidor ainda não respondeu. */
export function comRascunho(linha: Linha, rascunho: { id: string; campos: Campos } | null): Linha {
  const achado = rascunho && achar(linha, rascunho.id);
  if (!rascunho || !achado) return linha;
  return {
    ...linha,
    trilhas: linha.trilhas.map((trilha) =>
      trilha !== achado.trilha
        ? trilha
        : { ...trilha, itens: trilha.itens.map((i) => (i === achado.item ? comCampos(trilha.tipo, i, rascunho.campos) : i)) },
    ),
  };
}

/**
 * Um vídeo do Estúdio na tela. Os pedidos saem um de cada vez, na ordem dos cliques: a resposta de um ajuste antigo nunca
 * passa por cima de um novo. O que ainda não foi enviado aparece na tela na hora.
 */
export function useProjeto(id: string) {
  const [projeto, setProjeto] = useState<Projeto | null>(null);
  const [falta, setFalta] = useState<ErroApi | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [vez, setVez] = useState(0);
  const [rascunho, setRascunho] = useState<{ id: string; campos: Campos } | null>(null);
  const [salvando, setSalvando] = useState(0);
  const fila = useRef<Promise<unknown>>(Promise.resolve());
  const vivo = useRef(true);
  const rascunhoAgora = useRef<typeof rascunho>(null);
  const relogioDoAjuste = useRef<ReturnType<typeof setTimeout>>();
  const preferencias = useRef<api.Preferencias>({});
  const relogioDaPreferencia = useRef<ReturnType<typeof setTimeout>>();
  const guardar = useRef(() => {});

  const receber = useCallback((novo: Projeto) => {
    if (!vivo.current) return;
    setProjeto({ ...novo, ...preferencias.current });
    setVez((v) => v + 1);
  }, []);

  const ler = useCallback(async () => {
    try {
      receber(await api.lerProjeto(id));
      setFalta(null);
    } catch (x) {
      if (vivo.current) setFalta(x instanceof ErroApi ? x : new ErroApi(0, frase(x)));
    }
  }, [id, receber]);

  useEffect(() => {
    vivo.current = true;
    void ler();
    return () => {
      vivo.current = false;
      guardar.current(); // sair da tela não perde a última mudança
    };
  }, [ler]);

  /** Põe um pedido na fila. O que ele devolve é o projeto como ficou. */
  const pedir = useCallback(
    (acao: () => Promise<Projeto>): Promise<boolean> => {
      setSalvando((n) => n + 1);
      const feito = fila.current.then(async () => {
        try {
          receber(await acao());
          if (vivo.current) setErro(null);
          return true;
        } catch (x) {
          if (vivo.current) setErro(frase(x));
          return false;
        } finally {
          if (vivo.current) setSalvando((n) => n - 1);
        }
      });
      fila.current = feito;
      return feito;
    },
    [receber],
  );

  const enviarRascunho = useCallback((): Promise<boolean> => {
    clearTimeout(relogioDoAjuste.current);
    const pronto = rascunhoAgora.current;
    if (!pronto) return Promise.resolve(true);
    rascunhoAgora.current = null;
    return pedir(() => api.mudarLinha(id, [{ faz: "mudar", ...pronto }])).then((certo) => {
      // Só apaga o que foi enviado: a pessoa pode já estar mexendo de novo.
      if (vivo.current && !rascunhoAgora.current) setRascunho(null);
      return certo;
    });
  }, [id, pedir]);

  /** Muda um item da linha do tempo. `logo` envia sem esperar a mão parar. */
  const ajustar = useCallback(
    (item: string, campos: Campos, logo = false) => {
      if (rascunhoAgora.current && rascunhoAgora.current.id !== item) void enviarRascunho();
      const novo = { id: item, campos: { ...(rascunhoAgora.current?.campos ?? {}), ...campos } };
      rascunhoAgora.current = novo;
      setRascunho(novo);
      clearTimeout(relogioDoAjuste.current);
      if (logo) void enviarRascunho();
      else relogioDoAjuste.current = setTimeout(() => void enviarRascunho(), ESPERA_DO_AJUSTE_MS);
    },
    [enviarRascunho],
  );

  const mudar = useCallback(
    async (...mudancas: Mudanca[]) => {
      await enviarRascunho();
      return pedir(() => api.mudarLinha(id, mudancas));
    },
    [enviarRascunho, id, pedir],
  );
  const desfazer = useCallback(async () => {
    await enviarRascunho();
    return pedir(() => api.desfazer(id));
  }, [enviarRascunho, id, pedir]);
  const refazer = useCallback(async () => {
    await enviarRascunho();
    return pedir(() => api.refazer(id));
  }, [enviarRascunho, id, pedir]);

  const enviarPreferencias = useCallback((): Promise<boolean> => {
    clearTimeout(relogioDaPreferencia.current);
    const campos = preferencias.current;
    if (Object.keys(campos).length === 0) return Promise.resolve(true);
    return pedir(async () => {
      const novo = await api.mudarProjeto(id, campos).catch((x) => {
        // Recusado: a tela volta ao que está gravado.
        if (preferencias.current === campos) preferencias.current = {};
        void ler();
        throw x;
      });
      if (preferencias.current === campos) preferencias.current = {};
      return novo;
    });
  }, [id, ler, pedir]);

  guardar.current = () => {
    void enviarRascunho();
    void enviarPreferencias();
  };

  /** Nome, estilo pronto, formato, pedido e ajustes: aparece na hora e grava quando a mão para. */
  const preferir = useCallback(
    (campos: api.Preferencias) => {
      preferencias.current = { ...preferencias.current, ...campos };
      setProjeto((p) => (p ? { ...p, ...campos } : p));
      clearTimeout(relogioDaPreferencia.current);
      relogioDaPreferencia.current = setTimeout(() => void enviarPreferencias(), ESPERA_DA_PREFERENCIA_MS);
    },
    [enviarPreferencias],
  );

  const comTrabalho = useCallback((trabalho: Trabalho | null) => setProjeto((p) => (p ? { ...p, trabalho } : p)), []);

  const comecar = useCallback(
    async (acao: () => Promise<Trabalho>): Promise<boolean> => {
      if (!(await enviarRascunho()) || !(await enviarPreferencias())) return false;
      await fila.current; // um texto ou um arquivo arrumado que ainda está indo
      try {
        comTrabalho(await acao());
        setErro(null);
        return true;
      } catch (x) {
        setErro(frase(x));
        return false;
      }
    },
    [comTrabalho, enviarPreferencias, enviarRascunho],
  );
  const fazer = useCallback(
    (faz: Tarefa, presets: string[] = [], como?: api.ComoExportar) => comecar(() => api.fazer(id, faz, presets, como)),
    [comecar, id],
  );
  const escolher = useCallback((preset: string) => comecar(() => api.escolherVersao(id, preset)), [comecar, id]);
  const parar = useCallback(async () => {
    try {
      await api.parar(id);
      comTrabalho(await api.lerAndamento(id));
    } catch (x) {
      setErro(frase(x));
    }
  }, [comTrabalho, id]);

  // Enquanto algo está sendo feito, pergunta como vai; quando acaba, lê o projeto inteiro.
  const trabalho = projeto?.trabalho ?? null;
  useEffect(() => {
    if (!andando(trabalho)) return;
    const espera = setTimeout(async () => {
      try {
        const novo = await api.lerAndamento(id);
        if (!vivo.current) return;
        if (andando(novo)) comTrabalho(novo);
        else await ler();
      } catch {
        if (vivo.current && trabalho) comTrabalho({ ...trabalho }); // o painel piscou: tenta de novo na próxima vez
      }
    }, ESPERA_DO_ANDAMENTO_MS);
    return () => clearTimeout(espera);
  }, [comTrabalho, id, ler, trabalho]);

  const crua = projeto?.linha ?? null;
  const linha = useMemo(() => (crua ? comRascunho(crua, rascunho) : null), [crua, rascunho]);

  return {
    projeto,
    /** A linha do tempo com o ajuste que ainda está indo. */
    linha,
    falta,
    erro,
    esquecerErro: useCallback(() => setErro(null), []),
    vez,
    mexendo: rascunho !== null,
    salvando: salvando > 0,
    ocupado: andando(trabalho),
    ler,
    receber,
    pedir,
    ajustar,
    mudar,
    desfazer,
    refazer,
    preferir,
    gravarPreferencias: enviarPreferencias,
    fazer,
    escolher,
    parar,
  };
}

export type Estado = ReturnType<typeof useProjeto>;
