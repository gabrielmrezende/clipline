import { CSSProperties, useEffect, useRef, useState } from "react";
import * as api from "./api";
import { campo, fimDe } from "./linha";
import type { ItemCru, Linha } from "./tipos";

/** O que o vídeo deixa ver e ouvir na fita: um retrato a cada tanto e o desenho do som. Tudo tirado aqui no navegador. */
export interface Retratos {
  /** Uma imagem só, com os retratos lado a lado. */
  tira: string;
  quantos: number;
  /** Até que segundo do vídeo cada retrato vale. */
  ate: number[];
  /** Largura de um retrato para cada pixel de altura. */
  proporcao: number;
}

const ALTURA = 96;
const MAIS_RETRATOS = 60;
const PICOS_POR_SEGUNDO = 40;
const MAIOR_SOM_S = 240; // acima disso, abrir o som inteiro pesaria no navegador

const esperar = (alvo: HTMLVideoElement, evento: string) =>
  new Promise<void>((pronto, falhou) => {
    alvo.addEventListener(evento, () => pronto(), { once: true });
    alvo.addEventListener("error", () => falhou(new Error(evento)), { once: true });
  });

async function tirarRetratos(url: string, parou: () => boolean): Promise<Retratos | null> {
  const video = document.createElement("video");
  video.muted = true;
  video.preload = "auto";
  video.src = url;
  await esperar(video, "loadeddata");
  const { videoWidth: w, videoHeight: h, duration } = video;
  if (!w || !h || !Number.isFinite(duration) || duration <= 0) return null;
  const quantos = Math.min(MAIS_RETRATOS, Math.max(4, Math.ceil(duration * 2)));
  const passo = duration / quantos;
  const largura = Math.round((ALTURA * w) / h);
  const tela = document.createElement("canvas");
  tela.width = largura * quantos;
  tela.height = ALTURA;
  const pincel = tela.getContext("2d");
  if (!pincel) return null;
  for (let i = 0; i < quantos; i += 1) {
    if (parou()) return null;
    video.currentTime = Math.min(duration - 0.05, (i + 0.5) * passo);
    await esperar(video, "seeked");
    pincel.drawImage(video, i * largura, 0, largura, ALTURA);
  }
  video.removeAttribute("src");
  video.load();
  const imagem = await new Promise<Blob | null>((pronto) => tela.toBlob(pronto, "image/jpeg", 0.72));
  return imagem && !parou() 
    ? { tira: URL.createObjectURL(imagem), quantos, ate: Array.from({ length: quantos }, (_, i) => (i + 1) * passo), proporcao: w / h }
    : null;
}

const QUADROS_NO_MAXIMO = 24;
const SEGUNDOS_POR_QUADRO = 2;

/** Sem prévia ainda: poucos quadros pequenos, desenhados pelo servidor, um de cada vez. Cada trecho tem ao menos um. */
async function pedirQuadros(id: string, linha: Linha, parou: () => boolean): Promise<Retratos | null> {
  const itens = linha.trilhas.filter((t) => t.papel === "principal").flatMap((t) => t.itens).sort((a, b) => a.inicio - b.inicio);
  if (itens.length === 0) return null;
  let partes = itens.flatMap((item) => {
    const n = Math.max(1, Math.round(item.duracao / linha.fps / SEGUNDOS_POR_QUADRO));
    return Array.from({ length: n }, (_, i) => [item.inicio + (i * item.duracao) / n, i === n - 1 ? fimDe(item) : item.inicio + ((i + 1) * item.duracao) / n]);
  });
  if (partes.length > QUADROS_NO_MAXIMO) {
    const cada = linha.duracao / QUADROS_NO_MAXIMO;
    partes = Array.from({ length: QUADROS_NO_MAXIMO }, (_, i) => [i * cada, (i + 1) * cada]);
  }
  const proporcao = linha.largura / linha.altura;
  const largura = Math.round(ALTURA * proporcao);
  const tela = document.createElement("canvas");
  tela.width = largura * partes.length;
  tela.height = ALTURA;
  const pincel = tela.getContext("2d");
  if (!pincel) return null;
  for (const [i, [de, ate]] of partes.entries()) {
    if (parou()) return null;
    const imagem = new Image();
    imagem.src = api.quadro(id, Math.min(linha.duracao - 1, Math.floor((de + ate) / 2)), largura, "fita");
    await imagem.decode();
    pincel.drawImage(imagem, i * largura, 0, largura, ALTURA);
  }
  const imagem = await new Promise<Blob | null>((pronto) => tela.toBlob(pronto, "image/jpeg", 0.8));
  return imagem && !parou()
    ? { tira: URL.createObjectURL(imagem), quantos: partes.length, ate: partes.map(([, ate]) => ate / linha.fps), proporcao }
    : null;
}

/** O retrato que vale neste segundo, como fundo de uma caixa na proporção do vídeo. */
export function fundoDoRetrato({ tira, quantos, ate }: Retratos, segundo: number): CSSProperties {
  const achado = ate.findIndex((fim) => segundo < fim);
  const n = achado < 0 ? quantos - 1 : achado;
  return {
    backgroundImage: `url(${tira})`,
    backgroundSize: `${quantos * 100}% 100%`,
    backgroundPosition: `${quantos > 1 ? (n / (quantos - 1)) * 100 : 0}% 0`,
  };
}

async function tirarSom(url: string): Promise<number[] | null> {
  const dados = await (await fetch(url, { credentials: "same-origin" })).arrayBuffer();
  const som = await new OfflineAudioContext(1, 1, 22_050).decodeAudioData(dados);
  if (som.duration > MAIOR_SOM_S) return null;
  const canal = som.getChannelData(0);
  const tamanho = Math.max(1, Math.floor(som.sampleRate / PICOS_POR_SEGUNDO));
  const picos: number[] = [];
  let maior = 0.05;
  for (let i = 0; i < canal.length; i += tamanho) {
    let pico = 0;
    for (let j = i; j < Math.min(canal.length, i + tamanho); j += 4) pico = Math.max(pico, Math.abs(canal[j]));
    picos.push(pico);
    maior = Math.max(maior, pico);
  }
  return picos.map((p) => p / maior);
}

/** De que ponto da prévia saiu cada pedaço de gravação: depois de dividir ou tirar um trecho, a fita ainda acha o retrato. */
export interface Pedaco {
  arquivo: string;
  deUs: number;
  ateUs: number;
  segundos: number;
  velocidade: number;
}

export function pedacos(linha: Linha): Pedaco[] {
  return linha.trilhas
    .filter((t) => t.papel === "principal")
    .flatMap((t) => t.itens)
    .map((i) => {
      const velocidade = campo<number>("visual", i, "velocidade");
      const deUs = campo<number>("visual", i, "entrada_us");
      return {
        arquivo: campo<string>("visual", i, "arquivo"), deUs, velocidade, segundos: i.inicio / linha.fps,
        ateUs: deUs + (i.duracao / linha.fps) * velocidade * 1e6,
      };
    });
}

/** O segundo da prévia que mostra o quadro `k` do item. */
export function segundoNaPrevia(mapa: Pedaco[], item: ItemCru, k: number, fps: number): number {
  const arquivo = campo<string>("visual", item, "arquivo");
  const us = campo<number>("visual", item, "entrada_us") + (k / fps) * campo<number>("visual", item, "velocidade") * 1e6;
  const achado = arquivo && mapa.find((p) => p.arquivo === arquivo && p.deUs <= us + 1 && us <= p.ateUs + 1);
  return achado ? achado.segundos + (us - achado.deUs) / 1e6 / achado.velocidade : (item.inicio + k) / fps;
}

export function useRetratos(id: string, previa: { url: string; atual: boolean } | null, linha: Linha, ocupado: boolean) {
  const [retratos, setRetratos] = useState<Retratos | null>(null);
  const [som, setSom] = useState<number[] | null>(null);
  const mapa = useRef<Pedaco[]>([]);
  if (previa?.atual) mapa.current = pedacos(linha);
  const url = previa?.url ?? null;

  useEffect(() => {
    if (!url || typeof OfflineAudioContext === "undefined") return;
    let parou = false;
    let tira = "";
    void (async () => {
      try {
        const novos = await tirarRetratos(url, () => parou);
        if (novos && !parou) {
          tira = novos.tira;
          setRetratos(novos);
        } else if (novos) URL.revokeObjectURL(novos.tira);
      } catch {
        /* sem retratos a fita fica com a cor lisa */
      }
      try {
        const picos = await tirarSom(url);
        if (!parou) setSom(picos);
      } catch {
        /* um vídeo sem som */
      }
    })();
    return () => {
      parou = true;
      if (tira) URL.revokeObjectURL(tira);
    };
  }, [url]);

  // Um pedido só, ao abrir: depois de um ajuste, o mapa ainda acha o retrato de cada pedaço.
  const agora = useRef(linha);
  agora.current = linha;
  const semPrevia = !url && !ocupado;
  useEffect(() => {
    if (!semPrevia) return;
    let parou = false;
    let tira = "";
    const desta = agora.current;
    pedirQuadros(id, desta, () => parou)
      .then((novos) => {
        if (!novos) return;
        if (parou) return URL.revokeObjectURL(novos.tira);
        tira = novos.tira;
        mapa.current = pedacos(desta);
        setRetratos(novos);
      })
      .catch(() => undefined); // sem retratos a fita fica com a cor lisa
    return () => {
      parou = true;
      if (tira) {
        URL.revokeObjectURL(tira);
        setRetratos(null);
      }
    };
  }, [id, semPrevia]);

  return { retratos, som, mapa: mapa.current };
}

/** O desenho do som de um item, em porcentagem da caixa: largura 100, altura 100, espelhado no meio. */
export function desenhoDoSom(picos: number[], mapa: Pedaco[], item: ItemCru, fps: number, pontos: number): string {
  const cima: string[] = [];
  const baixo: string[] = [];
  for (let i = 0; i <= pontos; i += 1) {
    const s = segundoNaPrevia(mapa, item, (i / pontos) * item.duracao, fps);
    const pico = picos[Math.min(picos.length - 1, Math.max(0, Math.round(s * PICOS_POR_SEGUNDO)))] ?? 0;
    const x = ((i / pontos) * 100).toFixed(2);
    const metade = 2 + pico * 46;
    cima.push(`${x} ${(50 - metade).toFixed(1)}`);
    baixo.unshift(`${x} ${(50 + metade).toFixed(1)}`);
  }
  return `M${cima.join("L")}L${baixo.join("L")}Z`;
}

