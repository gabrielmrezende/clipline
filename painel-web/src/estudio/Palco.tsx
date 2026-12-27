import { KeyboardEvent, PointerEvent as Ponteiro, ReactNode, useCallback, useEffect, useRef, useState } from "react";
import * as api from "./api";
import { Icone } from "./campos";
import { Achado, caixaDe, fimDe, tempo } from "./linha";
import { textosDoEstudio } from "./textos";
import type { Caixa, Linha, Projeto } from "./tipos";

/** Onde a agulha está e se o vídeo está tocando. Quem manda no tempo é o vídeo; sem ele, a agulha só anda na mão. */
export function useTocador(linha: Linha) {
  const video = useRef<HTMLVideoElement>(null);
  const [quadro, setQuadro] = useState(0);
  const [tocando, setTocando] = useState(false);
  const [mudo, setMudo] = useState(false);
  const { fps, duracao } = linha;
  const ultimo = Math.max(0, duracao - 1);

  const ir = useCallback(
    (para: number) => {
      const novo = Math.max(0, Math.min(ultimo, Math.round(para)));
      setQuadro(novo);
      // Meio quadro adiante: no tempo exato, o navegador às vezes mostra o quadro de antes.
      if (video.current) video.current.currentTime = (novo + 0.5) / fps;
    },
    [fps, ultimo],
  );
  const alternar = useCallback(() => {
    const v = video.current;
    if (!v) return;
    if (v.paused) {
      if (v.ended || v.currentTime >= v.duration - 0.05) v.currentTime = 0;
      v.play()?.catch(() => setTocando(false));
    } else v.pause();
  }, []);

  // A linha encurtou (tirou um trecho): a agulha não fica depois do fim.
  useEffect(() => setQuadro((q) => Math.min(q, ultimo)), [ultimo]);

  useEffect(() => {
    if (!tocando) return;
    let vez = requestAnimationFrame(function andar() {
      if (video.current) setQuadro(Math.min(ultimo, Math.floor(video.current.currentTime * fps)));
      vez = requestAnimationFrame(andar);
    });
    return () => cancelAnimationFrame(vez);
  }, [tocando, fps, ultimo]);

  return { video, quadro, ir, tocando, setTocando, alternar, mudo, setMudo };
}

/** O lado maior do quadro solto, em pixels: o vídeo deitado aparece largo, e com a largura do vídeo em pé sairia borrado. */
const LADO_DO_QUADRO = 960;

export type Tocador = ReturnType<typeof useTocador>;

/**
 * O quadro desenhado pelo servidor com os ajustes de agora. Só um pedido por vez: enquanto ele vem, os que chegam no meio
 * são trocados pelo último. O quadro de antes fica na tela até o novo chegar, se for do mesmo ponto.
 */
function useQuadroSolto(ligado: boolean, id: string, numero: number, vez: number, largura: number) {
  const [pronto, setPronto] = useState<{ url: string; numero: number; vez: number } | null>(null);
  const [falhou, setFalhou] = useState(false);
  const querido = useRef<{ numero: number; vez: number } | null>(null);
  const indo = useRef(false);
  const vivo = useRef(true);

  const buscar = useCallback(() => {
    const alvo = querido.current;
    if (!alvo || indo.current) return;
    indo.current = true;
    const imagem = new Image();
    const url = api.quadro(id, alvo.numero, largura, `${alvo.vez}`);
    const acabou = (certo: boolean) => {
      indo.current = false;
      if (!vivo.current) return;
      if (certo) setPronto({ url, ...alvo });
      setFalhou(!certo);
      if (querido.current !== alvo) buscar();
    };
    imagem.onload = () => acabou(true);
    imagem.onerror = () => acabou(false);
    imagem.src = url;
  }, [id, largura]);

  useEffect(() => {
    vivo.current = true;
    return () => {
      vivo.current = false;
    };
  }, []);
  useEffect(() => {
    querido.current = ligado ? { numero, vez } : null;
    if (ligado) buscar();
  }, [buscar, ligado, numero, vez]);

  const serve = ligado && pronto?.numero === numero;
  return { url: serve ? pronto.url : null, atualizando: ligado && !falhou && !(serve && pronto.vez === vez), falhou: ligado && falhou };
}

interface Props {
  projeto: Projeto;
  /** O vídeo que toca, e se ele já tem os ajustes de agora. */
  previa: Projeto["previa"];
  linha: Linha;
  tocador: Tocador;
  vez: number;
  /** Há um ajuste que ainda não chegou ao servidor. */
  mexendo: boolean;
  selecionado: Achado | null;
  ocupado: boolean;
  aoMoverCaixa: (caixa: Caixa) => void;
  aoAtualizar: () => void;
  children?: ReactNode;
}

export function Palco({ projeto, previa, linha, tocador, vez, mexendo, selecionado, ocupado, aoMoverCaixa, aoAtualizar, children }: Props) {
  const t = textosDoEstudio();
  const { video, quadro, ir, tocando, setTocando, alternar, mudo, setMudo } = tocador;
  const atual = !!previa?.atual && !mexendo;
  // Com um item escolhido, o quadro já é pedido antes da primeira mudança: a gravação fica lida no servidor.
  const solto = useQuadroSolto(!tocando && !ocupado && (!atual || !!selecionado), projeto.id, quadro, vez, Math.round(LADO_DO_QUADRO * Math.min(1, linha.largura / linha.altura)));
  const mostrarSolto = !tocando && !atual && solto.url !== null;
  const agora = tempo(quadro / linha.fps, t.geral.virgula);

  return (
    <section className="palco" aria-label={t.palco.video}>
      <div className="palco-quadro" style={{ "--proporcao": linha.largura / linha.altura } as React.CSSProperties}>
        {previa ? (
          <video
            ref={video}
            src={previa.url}
            playsInline
            preload={projeto.previa ? "auto" : "metadata"}
            muted={mudo}
            aria-label={t.palco.video}
            onClick={alternar}
            onPlay={() => setTocando(true)}
            onPause={() => setTocando(false)}
            onEnded={() => setTocando(false)}
            onLoadedMetadata={(e) => {
              e.currentTarget.currentTime = (quadro + 0.5) / linha.fps;
            }}
          />
        ) : null}
        {mostrarSolto ? <img className="palco-solto" src={solto.url ?? ""} alt={t.palco.imagem(agora)} /> : null}
        {selecionado && !tocando && !ocupado ? <CaixaNoVideo achado={selecionado} quadro={quadro} aoMover={aoMoverCaixa} /> : null}
        {children}
      </div>
      <div className="tocador">
        <button type="button" className="tocador-tocar" aria-label={tocando ? t.palco.pausar : t.palco.tocar} disabled={!previa || ocupado} onClick={alternar}>
          <Icone nome={tocando ? "pausar" : "tocar"} tamanho={24} />
        </button>
        <span className="tocador-tempo">
          <b>{agora}</b> <span>/ {tempo(linha.duracao / linha.fps, t.geral.virgula)}</span>
        </span>
        {previa ? (
          <button type="button" className="so-icone" aria-label={mudo ? t.palco.comSom : t.palco.semSom} onClick={() => setMudo(!mudo)}>
            <Icone nome={mudo ? "mudo" : "som"} />
          </button>
        ) : null}
        {ocupado ? null : !previa ? (
          <p className="tocador-aviso">
            <span>{t.palco.semPrevia}</span>
            <button type="button" className="amarelo" onClick={aoAtualizar}>
              {t.palco.fazerPrevia}
            </button>
          </p>
        ) : !atual ? (
          <p className="tocador-aviso">
            <span role="status">{solto.falhou ? t.palco.semQuadro : solto.atualizando && !tocando ? t.palco.desenhando : t.palco.antiga}</span>
            <button type="button" className="amarelo" disabled={mexendo} onClick={aoAtualizar}>
              {t.palco.refazer}
            </button>
          </p>
        ) : null}
        {/* Pelo teclado, a agulha anda por aqui; a fita é para o mouse e o dedo. */}
        <input
          className="tocador-agulha"
          type="range"
          min={0}
          max={Math.max(0, linha.duracao - 1)}
          value={quadro}
          aria-label={t.fita.agulha}
          aria-valuetext={agora}
          onChange={(e) => ir(Number(e.target.value))}
        />
      </div>
      <p className="so-leitor" role="status">
        {projeto.trabalho?.estado === "pronto" && previa?.atual ? t.trabalho.pronto : ""}
      </p>
    </section>
  );
}

const arredondar = (v: number) => Number(v.toFixed(4));
const PASSO_DA_SETA = 0.01;
const IMA = 0.015;

/** O contorno do item escolhido por cima do vídeo: arrastar muda o lugar. */
function CaixaNoVideo({ achado, quadro, aoMover }: { achado: Achado; quadro: number; aoMover: Props["aoMoverCaixa"] }) {
  const t = textosDoEstudio().palco;
  const { trilha, item } = achado;
  const inteira = caixaDe(trilha.tipo, item);
  const [andando, setAndando] = useState<{ x: number; y: number } | null>(null);
  const inicio = useRef<{ px: number; py: number; w: number; h: number } | null>(null);
  const cobreTudo = inteira.w >= 0.999 && inteira.h >= 0.999;
  if (trilha.tipo === "som" || cobreTudo || quadro < item.inicio || quadro >= fimDe(item)) return null;
  const { x, y } = andando ?? inteira;

  // Encosta no meio da tela e segura dentro dela.
  const prender = (nx: number, ny: number) => {
    const meio = (1 - inteira.w) / 2;
    const px = Math.abs(nx - meio) < IMA ? meio : nx;
    const dentro = (v: number, tamanho: number) => Math.max(-tamanho / 2, Math.min(1 - tamanho / 2, v));
    return { x: arredondar(dentro(px, inteira.w)), y: arredondar(dentro(ny, inteira.h)) };
  };
  function pegar(e: Ponteiro<HTMLButtonElement>) {
    if (e.button !== 0) return;
    const { width, height } = e.currentTarget.parentElement!.getBoundingClientRect();
    e.currentTarget.setPointerCapture(e.pointerId);
    inicio.current = { px: e.clientX, py: e.clientY, w: width, h: height };
  }
  function levar(e: Ponteiro) {
    const de = inicio.current;
    if (!de) return;
    setAndando(prender(inteira.x + (e.clientX - de.px) / de.w, inteira.y + (e.clientY - de.py) / de.h));
  }
  function soltar() {
    if (inicio.current && andando && (andando.x !== inteira.x || andando.y !== inteira.y)) {
      aoMover({ ...inteira, ...andando });
    }
    inicio.current = null;
    setAndando(null);
  }
  function setas(e: KeyboardEvent) {
    const passo = e.shiftKey ? PASSO_DA_SETA * 5 : PASSO_DA_SETA;
    const [dx, dy] = { ArrowLeft: [-passo, 0], ArrowRight: [passo, 0], ArrowUp: [0, -passo], ArrowDown: [0, passo] }[e.key] ?? [0, 0];
    if (!dx && !dy) return;
    e.preventDefault();
    e.stopPropagation();
    aoMover({ ...inteira, x: arredondar(inteira.x + dx), y: arredondar(inteira.y + dy) });
  }

  return (
    <button
      type="button"
      className="caixa-no-video"
      aria-label={t.lugar}
      title={t.lugar}
      data-andando={andando ? true : undefined}
      data-no-meio={(andando && Math.abs(x + inteira.w / 2 - 0.5) < 0.0005) || undefined}
      style={{ left: `${x * 100}%`, top: `${y * 100}%`, width: `${inteira.w * 100}%`, height: `${inteira.h * 100}%` }}
      onPointerDown={pegar}
      onPointerMove={levar}
      onPointerUp={soltar}
      onPointerCancel={() => {
        inicio.current = null;
        setAndando(null);
      }}
      onKeyDown={setas}
    />
  );
}
