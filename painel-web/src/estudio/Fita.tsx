import "./fita.css";
import { KeyboardEvent, PointerEvent as Ponteiro, RefObject, memo, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { BotoesDaTrilha } from "./BotoesDaTrilha";
import { Icone } from "./campos";
import { doServidor } from "./frases";
import {
  Achado, achar, campo, doControle, encostar, escalaInteira, esticar, fimDe, mover, naOrdemDaTela, nomeDaTrilha, noQuadro, paraControle,
  podeDividir, pontas, presoNaTrilha, regua, rolagemDepoisDoZoom, tempo, tirar,
} from "./linha";
import type { Tocador } from "./Palco";
import { Pedaco, Retratos, desenhoDoSom, segundoNaPrevia } from "./retratos";
import { textosDoEstudio } from "./textos";
import type { Campos, ItemCru, Linha, Mudanca, Trilha } from "./tipos";

const IMA_PX = 7;
const ANDOU_PX = 3; // menos que isso é clique, e não arrasto

/** Como a pessoa reconhece o item: o texto dele, ou de onde veio. */
export function nomeDoItem(trilha: Trilha, item: ItemCru): string {
  const t = textosDoEstudio().fita;
  if (trilha.tipo === "texto") return campo<string>("texto", item, "texto");
  const trecho = (item.prova as { trecho?: string } | undefined)?.trecho;
  if (trecho) return trecho;
  // O motivo diz mais que o nome do arquivo: "mostra quanto falta", e não "cor".
  if (typeof item.motivo === "string" && item.motivo) return doServidor(item.motivo);
  const arquivo = campo<string>(trilha.tipo, item, "arquivo");
  if (arquivo) return arquivo.replace(/^.*\//, "").replace(/\.[^.]+$/, "").replace(/[-_]+/g, " ");
  return trilha.tipo === "som" ? t.som : t.cor;
}

interface Props {
  linha: Linha;
  tocador: Tocador;
  escolhido: string | null;
  aoEscolher: (id: string | null) => void;
  aoAjustar: (id: string, campos: Campos) => void;
  aoMudar: (...mudancas: Mudanca[]) => void;
  desligado: boolean;
  retratos: Retratos | null;
  som: number[] | null;
  mapa: Pedaco[];
}

/** A fita: as trilhas em escala de tempo, com a agulha, embaixo do vídeo. */
export function Fita(props: Props) {
  const { linha, tocador, escolhido, aoEscolher, aoAjustar, aoMudar, desligado, retratos, som, mapa } = props;
  const t = textosDoEstudio();
  const { fps, duracao } = linha;
  const janela = useRef<HTMLDivElement>(null);
  const [largura, setLargura] = useState(800);
  const [zoom, setZoom] = useState(0);
  const [visto, setVisto] = useState<[number, number]>([0, 2000]); // pixels da fita que estão à vista, com folga
  const [trecho, setTrecho] = useState<[number, number] | null>(null);
  const [arrasto, setArrasto] = useState<{ id: string; campos: Campos } | null>(null);
  const inteira = escalaInteira(largura - 2, duracao);
  const escala = doControle(zoom, inteira);
  const trilhas = useMemo(() => naOrdemDaTela(linha), [linha]);
  const achado = achar(linha, escolhido);
  const { quadro, ir } = tocador;

  useLayoutEffect(() => {
    const caixa = janela.current;
    if (!caixa) return;
    const medir = () => setLargura(Math.max(200, caixa.clientWidth));
    medir();
    if (typeof ResizeObserver === "undefined") return;
    const olho = new ResizeObserver(medir);
    olho.observe(caixa);
    return () => olho.disconnect();
  }, []);

  const olhar = useCallback(() => {
    const caixa = janela.current;
    if (!caixa) return;
    // Em passos de meia janela: rolar não redesenha a cada pixel.
    const passo = Math.max(100, caixa.clientWidth / 2);
    const de = Math.floor(caixa.scrollLeft / passo) * passo - passo;
    setVisto((v) => (v[0] === de && v[1] === de + passo * 5 ? v : [de, de + passo * 5]));
  }, []);
  useLayoutEffect(olhar, [olhar, escala, largura]);

  // O zoom gira em volta da agulha quando ela está à vista; senão, do meio.
  const depois = useRef<number | null>(null);
  function aproximar(novo: number, ancora?: number) {
    const caixa = janela.current;
    const preso = Math.max(0, Math.min(1, novo));
    if (caixa) {
      const naJanela = quadro * escala - caixa.scrollLeft;
      const ponto = ancora ?? (naJanela >= 0 && naJanela <= caixa.clientWidth ? naJanela : caixa.clientWidth / 2);
      depois.current = rolagemDepoisDoZoom(caixa.scrollLeft, ponto, escala, doControle(preso, inteira));
    }
    setZoom(preso);
  }
  useLayoutEffect(() => {
    if (depois.current !== null && janela.current) janela.current.scrollLeft = depois.current;
    depois.current = null;
  }, [escala]);

  // Ctrl com a roda aproxima, como nos mapas. O ouvinte é direto porque o do React não deixa segurar a página.
  const aproximarAgora = useRef(aproximar);
  aproximarAgora.current = aproximar;
  const zoomAgora = useRef(zoom);
  zoomAgora.current = zoom;
  useEffect(() => {
    const caixa = janela.current;
    if (!caixa) return;
    const roda = (e: WheelEvent) => {
      if (!e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      aproximarAgora.current(zoomAgora.current - e.deltaY * 0.002, e.clientX - caixa.getBoundingClientRect().left);
    };
    caixa.addEventListener("wheel", roda, { passive: false });
    return () => caixa.removeEventListener("wheel", roda);
  }, []);

  // Tocando, a janela acompanha a agulha.
  useEffect(() => {
    const caixa = janela.current;
    if (!caixa || !tocador.tocando) return;
    const x = quadro * escala;
    if (x < caixa.scrollLeft || x > caixa.scrollLeft + caixa.clientWidth - 40) caixa.scrollLeft = x - 40;
  }, [quadro, escala, tocador.tocando]);

  const imas = useMemo(() => [...pontas(linha, arrasto?.id ?? null)], [linha, arrasto?.id]);

  function escolher(item: ItemCru) {
    aoEscolher(item.id);
    // Vai para dentro do item, a não ser que a agulha já esteja nele. Um tanto adiante: a legenda já entrou.
    if (quadro < item.inicio || quadro >= fimDe(item)) ir(item.inicio + Math.min(Math.round(fps * 0.4), Math.floor(item.duracao / 2)));
  }

  function teclas(e: KeyboardEvent<HTMLElement>) {
    if ((e.target as HTMLElement).closest("input, .trilha-botoes")) return;
    const trilha = achado?.trilha;
    if (e.key === " ") {
      e.preventDefault();
      tocador.alternar();
    } else if ((e.key === "ArrowRight" || e.key === "ArrowLeft") && trilha) {
      e.preventDefault();
      const lugar = trilha.itens.indexOf(achado.item) + (e.key === "ArrowRight" ? 1 : -1);
      focar(trilha.itens[lugar]);
    } else if ((e.key === "ArrowUp" || e.key === "ArrowDown") && trilha) {
      e.preventDefault();
      const outra = trilhas[trilhas.indexOf(trilha) + (e.key === "ArrowDown" ? 1 : -1)];
      if (outra) focar(noQuadro(outra, quadro) ?? outra.itens.find((i) => i.inicio >= quadro) ?? outra.itens[outra.itens.length - 1]);
    } else if ((e.key === "Delete" || e.key === "Backspace") && achado && !achado.trilha.trancada && !desligado) {
      e.preventDefault();
      aoMudar(tirar(achado));
    } else if ((e.key === "s" || e.key === "S") && !e.ctrlKey && !e.metaKey) {
      dividir();
    } else if (e.key === "Escape") aoEscolher(null);
  }
  function focar(item: ItemCru | undefined) {
    if (!item) return;
    escolher(item);
    requestAnimationFrame(() => {
      const alvo = janela.current?.querySelector<HTMLElement>(`[data-item="${CSS.escape(item.id)}"]`);
      alvo?.focus({ preventScroll: true });
      alvo?.scrollIntoView?.({ block: "nearest", inline: "nearest" });
    });
  }

  const acoes = useRef<Acoes>(null!);
  acoes.current = {
    escolher,
    arrastar: (id, campos) => setArrasto(campos && { id, campos }),
    soltar: (id, campos) => {
      setArrasto(null);
      aoAjustar(id, campos);
    },
  };

  // Sem nada escolhido, divide o vídeo principal.
  const principal = linha.trilhas.find((x) => x.papel === "principal");
  const paraDividir = achado?.item ?? (principal ? noQuadro(principal, quadro) : null);
  const donaDoCorte = achado?.trilha ?? principal;
  const divide = !!paraDividir && !donaDoCorte?.trancada && podeDividir(paraDividir, quadro);
  function dividir() {
    if (paraDividir && divide && !desligado) aoMudar({ faz: "dividir", id: paraDividir.id, quadro: quadro - paraDividir.inicio });
  }
  function abrirTrecho() {
    if (trecho) return setTrecho(null);
    const tamanho = Math.min(duracao - 3, Math.round(fps * 2));
    const de = Math.max(0, Math.min(quadro, duracao - tamanho));
    setTrecho([de, de + tamanho]);
  }

  return (
    <section className="fita-do-video" aria-label={t.fita.rotulo} onKeyDown={teclas}>
      <div className="fita-ferramentas">
        <button type="button" disabled={desligado || !divide} onClick={dividir}>
          <Icone nome="dividir" /> <span>{t.fita.dividir}</span>
        </button>
        <button type="button" disabled={desligado || !achado || achado.trilha.trancada} onClick={() => achado && aoMudar(tirar(achado))}>
          <Icone nome="tirar" /> <span>{t.fita.tirar}</span>
        </button>
        <button type="button" aria-pressed={trecho !== null} disabled={desligado || duracao < 7} onClick={abrirTrecho}>
          <Icone nome="trecho" /> <span>{t.fita.trecho}</span>
        </button>
        {trecho ? (
          <button
            type="button"
            className="amarelo"
            disabled={desligado || trecho[1] <= trecho[0]}
            onClick={() => {
              aoMudar({ faz: "tirar_trecho", de: trecho[0], ate: trecho[1] });
              ir(trecho[0]);
              setTrecho(null);
            }}
          >
            {t.fita.tirarSegundos(((trecho[1] - trecho[0]) / fps).toFixed(1).replace(".", t.geral.virgula))}
          </button>
        ) : null}
        <div className="fita-zoom">
          <button type="button" className="fita-inteiro" disabled={zoom === 0} onClick={() => aproximar(0)}>
            {t.fita.inteiro}
          </button>
          <input type="range" min={0} max={1} step={0.01} value={paraControle(escala, inteira)} aria-label={t.fita.zoom} onChange={(e) => aproximar(Number(e.target.value))} />
        </div>
      </div>
      <div className="fita-corpo">
        <div className="fita-nomes">
          {trilhas.map((trilha) => (
            <div key={trilha.id} data-papel={trilha.papel} data-tipo={trilha.tipo}>
              <span aria-hidden="true">{nomeDaTrilha(trilha)}</span>
              <BotoesDaTrilha trilha={trilha} desligado={desligado} aoMudar={aoMudar} />
            </div>
          ))}
        </div>
        <div className="fita-janela" ref={janela} onScroll={olhar} tabIndex={-1}>
          <div className="pista" style={{ width: duracao * escala }}>
            <Regua linha={linha} escala={escala} visto={visto} janela={janela} imas={imas} aoIr={ir} />
            <Trilhas {...{ linha, trilhas, escala, visto, escolhido, arrasto, desligado, imas, retratos, som, mapa, acoes }} />
            {trecho ? <Trecho trecho={trecho} escala={escala} duracao={duracao} fps={fps} imas={imas} janela={janela} aoMudar={setTrecho} /> : null}
            <div className="agulha" style={{ transform: `translateX(${quadro * escala}px)` }} />
          </div>
        </div>
      </div>
      <p className="fita-ajuda">{t.fita.ajuda}</p>
    </section>
  );
}

const xNaPista = (janela: RefObject<HTMLDivElement>, clientX: number) => {
  const caixa = janela.current;
  return caixa ? clientX - caixa.getBoundingClientRect().left + caixa.scrollLeft : 0;
};

function Regua({ linha, escala, visto, janela, imas, aoIr }: {
  linha: Linha; escala: number; visto: [number, number]; janela: RefObject<HTMLDivElement>; imas: number[]; aoIr: (quadro: number) => void;
}) {
  const t = textosDoEstudio().geral;
  const pegou = useRef(false);
  const marcas = regua(linha.duracao, linha.fps, escala);
  const decimos = marcas.length > 1 && marcas[1].segundos < 1;
  const levar = (e: Ponteiro) => {
    const quadro = xNaPista(janela, e.clientX) / escala;
    aoIr(e.shiftKey ? encostar(Math.round(quadro), imas, IMA_PX / escala) : quadro);
  };
  return (
    <div
      className="regua"
      onPointerDown={(e) => {
        if (e.button !== 0) return;
        pegou.current = true;
        e.currentTarget.setPointerCapture(e.pointerId);
        levar(e);
      }}
      onPointerMove={(e) => pegou.current && levar(e)}
      onPointerUp={() => (pegou.current = false)}
      onPointerCancel={() => (pegou.current = false)}
    >
      {marcas
        .filter(({ quadro }) => quadro * escala >= visto[0] && quadro * escala <= visto[1])
        .map(({ quadro, segundos }) => (
          <span key={quadro} style={{ transform: `translateX(${quadro * escala}px)` }}>
            {decimos ? tempo(segundos, t.virgula) : tempo(segundos, t.virgula).slice(0, -2)}
          </span>
        ))}
    </div>
  );
}

interface Acoes {
  escolher: (item: ItemCru) => void;
  arrastar: (id: string, campos: Campos | null) => void;
  soltar: (id: string, campos: Campos) => void;
}

interface DaPista {
  linha: Linha;
  escala: number;
  visto: [number, number];
  desligado: boolean;
  imas: number[];
  retratos: Retratos | null;
  som: number[] | null;
  mapa: Pedaco[];
  /** Numa referência: enquanto o vídeo toca, a agulha anda e as trilhas não são desenhadas de novo. */
  acoes: RefObject<Acoes>;
}

const Trilhas = memo(function Trilhas({ trilhas, escolhido, arrasto, ...resto }: DaPista & {
  trilhas: Trilha[]; escolhido: string | null; arrasto: { id: string; campos: Campos } | null;
}) {
  const { escala, visto } = resto;
  return (
    <>
      {trilhas.map((trilha) => (
        <div key={trilha.id} className="trilha" data-papel={trilha.papel} data-tipo={trilha.tipo} data-apagada={trilha.escondida || (trilha.calada && trilha.tipo === "som") || undefined}>
          {trilha.itens.map((item) => {
            const mexido = arrasto?.id === item.id ? { ...item, ...arrasto.campos } : item;
            const [de, ate] = [mexido.inicio * escala, fimDe(mexido) * escala];
            if ((ate < visto[0] || de > visto[1]) && item.id !== escolhido) return null;
            return (
              <Item
                key={item.id}
                {...resto}
                trilha={trilha}
                item={mexido}
                original={item}
                marcado={item.id === escolhido}
                // Um item só entra na ordem do Tab: o escolhido ou, sem ele, o primeiro da trilha de cima.
                noTab={escolhido ? item.id === escolhido : trilha === trilhas[0] && item === trilha.itens[0]}
              />
            );
          })}
        </div>
      ))}
    </>
  );
});

interface PropsDoItem extends DaPista {
  trilha: Trilha;
  item: ItemCru;
  original: ItemCru;
  marcado: boolean;
  noTab: boolean;
}

function Item(p: PropsDoItem) {
  const { trilha, item, original, linha, escala, marcado, desligado, acoes } = p;
  const t = textosDoEstudio();
  const pego = useRef<{ x: number; como: "mover" | "inicio" | "fim"; campos: Campos | null } | null>(null);
  const dono: Achado = { trilha, item: original };
  const preso = presoNaTrilha(trilha) || !!trilha.trancada || desligado || campo<boolean>(trilha.tipo, item, "trava");
  const nome = nomeDoItem(trilha, item);
  const [de, ate] = [item.inicio / linha.fps, fimDe(item) / linha.fps].map((s) => tempo(s, t.geral.virgula));
  const travado = campo<boolean>(trilha.tipo, item, "trava");
  const seu = campo<string>(trilha.tipo, item, "quem") === "pessoa";
  const larguraPx = item.duracao * escala;

  function pegar(e: Ponteiro<HTMLElement>, como: "mover" | "inicio" | "fim") {
    if (e.button !== 0) return;
    e.stopPropagation();
    if (como === "mover") acoes.current?.escolher(original);
    if (preso) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    pego.current = { x: e.clientX, como, campos: null };
  }
  function levar(e: Ponteiro<HTMLElement>) {
    const agora = pego.current;
    if (!agora) return;
    const andou = e.clientX - agora.x;
    if (!agora.campos && Math.abs(andou) < ANDOU_PX) return;
    const quadros = andou / escala;
    const folga = IMA_PX / escala;
    if (agora.como === "mover") {
      const livre = Math.round(original.inicio + quadros);
      const peloComeco = encostar(livre, p.imas, folga);
      const peloFim = encostar(livre + original.duracao, p.imas, folga) - original.duracao;
      agora.campos = mover(dono, peloComeco !== livre ? peloComeco : peloFim, linha.duracao);
    } else {
      const ponta = agora.como === "inicio" ? original.inicio : fimDe(original);
      agora.campos = esticar(dono, agora.como, encostar(Math.round(ponta + quadros), p.imas, folga), linha);
    }
    acoes.current?.arrastar(original.id, agora.campos);
  }
  function soltar() {
    const campos = pego.current?.campos;
    pego.current = null;
    if (campos) acoes.current?.soltar(original.id, campos);
  }
  const largar = () => {
    pego.current = null;
    acoes.current?.arrastar(original.id, null);
  };
  const alca = (ponta: "inicio" | "fim") => (
    <span
      className="alca"
      data-ponta={ponta}
      aria-hidden="true"
      onPointerDown={(e) => pegar(e, ponta)}
      onPointerMove={levar}
      onPointerUp={soltar}
      onPointerCancel={largar}
    />
  );

  return (
    <div className="item" data-marcado={marcado || undefined} data-preso={preso || undefined} data-curto={larguraPx < 34 || undefined}
      style={{ transform: `translateX(${item.inicio * escala}px)`, width: Math.max(3, larguraPx) }}>
      <button
        type="button"
        data-item={item.id}
        aria-pressed={marcado}
        aria-label={[t.fita.item(nomeDaTrilha(trilha), nome, de, ate), seu ? t.fita.seu : "", travado ? t.fita.travado : ""].filter(Boolean).join(", ")}
        title={nome}
        tabIndex={p.noTab ? 0 : -1}
        onClick={(e) => e.detail === 0 && acoes.current?.escolher(original)} // com o mouse, já escolheu ao apertar
        onPointerDown={(e) => pegar(e, "mover")}
        onPointerMove={levar}
        onPointerUp={soltar}
        onPointerCancel={largar}
      >
        {trilha.papel === "principal" ? <Imagens {...p} larguraPx={larguraPx} /> : null}
        {trilha.papel === "principal" ? null : trilha.tipo === "visual" && !campo<string>("visual", item, "arquivo") ? (
          <span className="item-cor" style={{ background: campo<string>("visual", item, "cor_lisa") || undefined }} />
        ) : null}
        {trilha.papel === "principal" ? null : <span className="item-nome">{nome}</span>}
        {travado ? <Icone nome="trava" tamanho={14} /> : null}
        {seu ? <span className="item-seu" /> : null}
      </button>
      {marcado && !preso ? (
        <>
          {alca("inicio")}
          {alca("fim")}
        </>
      ) : null}
    </div>
  );
}

const ALTURA_DO_RETRATO = 44;

/** Os retratos da gravação em escala, só os que estão à vista, com o desenho do som por baixo. */
const Imagens = memo(function Imagens({ item, linha, escala, visto, retratos, som, mapa, larguraPx }: PropsDoItem & { larguraPx: number }) {
  const inicioPx = item.inicio * escala;
  const lado = retratos ? Math.max(12, ALTURA_DO_RETRATO * retratos.proporcao) : 0;
  const [de, ate] = [Math.max(0, visto[0] - inicioPx), Math.min(larguraPx, visto[1] - inicioPx)];
  const vagas = [];
  if (retratos && lado) {
    for (let x = Math.floor(de / lado) * lado; x < ate; x += lado) {
      const s = segundoNaPrevia(mapa, item, Math.min(item.duracao - 1, (x + lado / 2) / escala), linha.fps);
      vagas.push({ x, n: Math.max(0, Math.min(retratos.quantos - 1, Math.floor(s / retratos.passo))) });
    }
  }
  return (
    <span className="item-imagens">
      {vagas.map(({ x, n }) => (
        <span
          key={x}
          style={{
            left: x, width: lado + 0.5, backgroundImage: `url(${retratos!.tira})`,
            backgroundSize: `${retratos!.quantos * 100}% 100%`,
            backgroundPosition: `${retratos!.quantos > 1 ? (n / (retratos!.quantos - 1)) * 100 : 0}% 0`,
          }}
        />
      ))}
      {som ? (
        <svg viewBox="0 0 100 100" preserveAspectRatio="none">
          <path d={desenhoDoSom(som, mapa, item, linha.fps, Math.max(8, Math.min(600, Math.round(larguraPx / 3))))} />
        </svg>
      ) : null}
    </span>
  );
});

/** O pedaço marcado para sair, com uma alça em cada ponta. As alças também andam pelo teclado. */
function Trecho({ trecho, escala, duracao, fps, imas, janela, aoMudar }: {
  trecho: [number, number]; escala: number; duracao: number; fps: number; imas: number[];
  janela: RefObject<HTMLDivElement>; aoMudar: (trecho: [number, number]) => void;
}) {
  const t = textosDoEstudio();
  const pegou = useRef(false);
  const por = (ponta: 0 | 1, quadro: number) => {
    const preso = Math.max(0, Math.min(duracao, Math.round(quadro)));
    aoMudar(ponta === 0 ? [Math.min(preso, trecho[1] - 1), trecho[1]] : [trecho[0], Math.max(preso, trecho[0] + 1)]);
  };
  return (
    <div className="trecho" style={{ transform: `translateX(${trecho[0] * escala}px)`, width: (trecho[1] - trecho[0]) * escala }}>
      {([0, 1] as const).map((ponta) => (
        <span
          key={ponta}
          className="trecho-alca"
          data-ponta={ponta ? "fim" : "inicio"}
          role="slider"
          tabIndex={0}
          aria-label={ponta ? t.fita.trechoAte : t.fita.trechoDe}
          aria-valuemin={0}
          aria-valuemax={duracao}
          aria-valuenow={trecho[ponta]}
          aria-valuetext={tempo(trecho[ponta] / fps, t.geral.virgula)}
          onPointerDown={(e) => {
            e.stopPropagation();
            pegou.current = true;
            e.currentTarget.setPointerCapture(e.pointerId);
          }}
          onPointerMove={(e) => pegou.current && por(ponta, encostar(Math.round(xNaPista(janela, e.clientX) / escala), imas, IMA_PX / escala))}
          onPointerUp={() => (pegou.current = false)}
          onPointerCancel={() => (pegou.current = false)}
          onKeyDown={(e) => {
            const passo = e.shiftKey ? fps : 1;
            const anda = e.key === "ArrowRight" ? passo : e.key === "ArrowLeft" ? -passo : 0;
            if (!anda) return;
            e.preventDefault();
            e.stopPropagation();
            por(ponta, trecho[ponta] + anda);
          }}
        />
      ))}
    </div>
  );
}
