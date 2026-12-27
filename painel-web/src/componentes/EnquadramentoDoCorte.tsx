import "./enquadramentoDoCorte.css";
import { CSSProperties, PointerEvent, useEffect, useId, useRef, useState } from "react";
import { CenaDoCorte, Cenas, JanelaDoQuadro, MudancaDeCena, lerCenas, relogio } from "../api";
import { frase } from "../frase";
import { doServidor } from "../servidor";
import { numero, textos } from "../textos";
import { Ajuste } from "./Ajuste";
import { EsqueletoLinhas } from "./Esqueleto";
import { estaEmPe, proporcaoDe } from "./formato";
import { CenaMudada, ZOOM_MAXIMO, mover, paraMandar, retangulo, tamanho, trocarTela } from "./janela";

const SEM_FOLGA = 0.995; // a janela já pega o quadro de ponta a ponta: não há para onde arrastar
const pct = (n: number) => `${n * 100}%`;

interface Props {
  ep: string;
  n: string;
  sinal: number;
  ocupado: boolean;
  aoMontar: (versao: string, cenas: MudancaDeCena[]) => void;
}

/** A parte do vídeo original que aparece no corte, cena por cena, para arrastar com o dedo ou com o mouse. */
export function EnquadramentoDoCorte(props: Props) {
  return (
    <Ajuste titulo={textos().corte.enquadramento.titulo}>
      <Mesa key={props.sinal} {...props} />
    </Ajuste>
  );
}

function Mesa({ ep, n, ocupado, aoMontar }: Props) {
  const t = textos().corte.enquadramento;
  const [dados, setDados] = useState<Cenas | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [aberta, setAberta] = useState(0);
  const [mudadas, setMudadas] = useState<Record<number, CenaMudada>>({});

  useEffect(() => {
    let vivo = true;
    lerCenas(ep, n)
      .then((lidas) => vivo && setDados(lidas))
      .catch((x) => vivo && setErro(frase(x)));
    return () => {
      vivo = false;
    };
  }, [ep, n]);

  if (erro) {
    return (
      <p role="alert" className="mensagem-erro">
        {erro}
      </p>
    );
  }
  if (!dados) return <EsqueletoLinhas rotulo={t.carregando} linhas={3} />;
  if (!dados.disponivel || !dados.cenas.length) return <p className="ver-suave">{doServidor(dados.motivo)}</p>;

  const cena = dados.cenas[aberta] ?? dados.cenas[0];
  const comoEsta = (c: CenaDoCorte): CenaMudada => mudadas[c.numero] ?? { tela: "", janelas: c.janelas };
  const pedido = dados.cenas.flatMap((c) => (mudadas[c.numero] ? paraMandar(c, mudadas[c.numero]) ?? [] : []));
  const mudou = (c: CenaDoCorte) => pedido.some((p) => p.numero === c.numero);
  const mudar = (nova: CenaMudada) => setMudadas((m) => ({ ...m, [cena.numero]: nova }));

  return (
    <>
      <p className="ver-suave">{t.ajuda(estaEmPe(dados))}</p>
      {dados.cenas.length > 1 ? (
        <ul className="cenas" aria-label={t.cenas}>
          {dados.cenas.map((c, i) => (
            <li key={c.numero}>
              <button type="button" className="cena" aria-pressed={c === cena} onClick={() => setAberta(i)}>
                <Previa cena={c} vista={comoEsta(c)} dados={dados} />
                <span className="so-leitor">{t.cena(relogio(c.em), numero(c.dura))}</span>
                <span aria-hidden="true">{relogio(c.em)}</span>
                {mudou(c) ? <span className="cena-mudada">{t.mudada}</span> : null}
              </button>
            </li>
          ))}
        </ul>
      ) : null}
      <Cena key={cena.numero} cena={cena} vista={comoEsta(cena)} dados={dados} aoMudar={mudar} />
      <div className="ajuste-fim">
        <button type="button" className="primario" disabled={ocupado || !pedido.length} onClick={() => aoMontar(dados.versao, pedido)}>
          {t.montar(pedido.length)}
        </button>
        {mudou(cena) ? (
          <button type="button" className="discreto" onClick={() => mudar({ tela: "", janelas: cena.janelas })}>
            {t.desfazer}
          </button>
        ) : null}
      </div>
    </>
  );
}

function Cena({ cena, vista, dados, aoMudar }: { cena: CenaDoCorte; vista: CenaMudada; dados: Cenas; aoMudar: (m: CenaMudada) => void }) {
  const t = textos().corte.enquadramento;
  const id = useId();
  const [qual, setQual] = useState(0);
  const parte = Math.min(qual, Math.max(0, vista.janelas.length - 1));
  const janela = vista.janelas[parte] as JanelaDoQuadro | undefined;
  const perto = Math.max(ZOOM_MAXIMO, (vista.tela === "" && cena.janelas[parte]?.zoom) || 0);
  const nomes = vista.janelas[1]?.topo ? t.parte : t.parteDoLado;
  const trocar = (nova: JanelaDoQuadro) => aoMudar({ ...vista, janelas: vista.janelas.map((j, i) => (i === parte ? nova : j)) });
  // Só com a pessoa ou a imagem na tela: quem publica em faixa em todas as cenas escolheu isso no estilo do canal.
  const jeitos = dados.cenas.every((c) => c.tela === "faixa") ? [] : (["cheio", "inteiro"] as const).filter((j) => j !== cena.tela);

  return (
    <div className="enquadrar">
      <div className="enquadrar-palco">
        <Palco cena={cena} janelas={vista.janelas} parte={parte} forma={dados.forma} dica={t.arrastar(estaEmPe(dados))} aoMover={trocar} aoTrocarParte={setQual} />
        {jeitos.length ? (
          <div className="enquadrar-jeito" role="group" aria-labelledby={`${id}-jeito`}>
            <span id={`${id}-jeito`}>{t.jeito}</span>
            {(["", ...jeitos] as const).map((j) => (
              <button key={j} type="button" aria-pressed={vista.tela === j} onClick={() => aoMudar(trocarTela(cena, j, dados.forma, proporcaoDe(dados)))}>
                {j ? t.telas[j] : t.manter(t.telas[cena.tela] ?? cena.tela)}
              </button>
            ))}
          </div>
        ) : null}
        {vista.janelas.length > 1 ? (
          <div className="enquadrar-jeito" role="group" aria-label={t.partes}>
            {vista.janelas.map((_, i) => (
              <button key={i} type="button" aria-pressed={i === parte} onClick={() => setQual(i)}>
                {nomes[i]}
              </button>
            ))}
          </div>
        ) : null}
        {janela ? <Barras janela={janela} perto={perto} aoMover={trocar} /> : <p className="ver-suave">{t.inteira(sobra(dados))}</p>}
        {cena.segue && vista.tela === "" ? <p className="ver-suave">{t.segue}</p> : null}
      </div>
      <figure className="enquadrar-previa">
        <Previa cena={cena} vista={vista} dados={dados} legenda />
        <figcaption>{t.previa(estaEmPe(dados))}</figcaption>
      </figure>
    </div>
  );
}

/** O quadro original com as janelas por cima. Arrastar move a escolhida; tocar fora dela leva o meio dela até lá. */
function Palco({ cena, janelas, parte, forma, dica, aoMover, aoTrocarParte }: {
  cena: CenaDoCorte;
  janelas: JanelaDoQuadro[];
  parte: number;
  forma: number;
  dica: string;
  aoMover: (j: JanelaDoQuadro) => void;
  aoTrocarParte: (i: number) => void;
}) {
  const palco = useRef<HTMLDivElement>(null);
  const pega = useRef<{ ponteiro: number; x: number; y: number; de: JanelaDoQuadro } | null>(null);

  function pegar(e: PointerEvent<HTMLDivElement>) {
    if (pega.current || e.button > 0) return; // um segundo dedo no meio do arrasto não puxa a janela
    const alvo = e.currentTarget;
    alvo.setPointerCapture?.(e.pointerId);
    pega.current = { ponteiro: e.pointerId, x: e.clientX, y: e.clientY, de: janelas[parte] };
  }
  function arrastar(e: PointerEvent<HTMLDivElement>) {
    const p = pega.current;
    const caixa = palco.current?.getBoundingClientRect();
    if (!p || p.ponteiro !== e.pointerId || !caixa?.width) return;
    aoMover(mover(p.de, { x: p.de.x + (e.clientX - p.x) / caixa.width, y: p.de.y + (e.clientY - p.y) / caixa.height }));
  }
  function soltar(e: PointerEvent<HTMLDivElement>) {
    if (pega.current?.ponteiro === e.pointerId) pega.current = null;
  }

  return (
    <div
      ref={palco}
      className="palco"
      style={{ aspectRatio: String(forma) }}
      onClick={(e) => {
        const caixa = palco.current?.getBoundingClientRect();
        if (e.target !== e.currentTarget || !janelas.length || !caixa?.width) return;
        aoMover(mover(janelas[parte], { x: (e.clientX - caixa.left) / caixa.width, y: (e.clientY - caixa.top) / caixa.height }));
      }}
    >
      <img src={cena.imagem} alt="" draggable={false} />
      {janelas.map((j, i) => {
        const r = retangulo(j);
        const escolhida = i === parte;
        const soDeLado = r.altura >= SEM_FOLGA; // dá para rolar a página por cima dela
        return (
          <div
            key={i}
            className="janela"
            data-escolhida={escolhida || undefined}
            data-parada={(r.altura >= SEM_FOLGA && r.largura >= SEM_FOLGA) || undefined}
            title={escolhida ? dica : undefined}
            style={{ left: pct(r.esquerda), top: pct(r.topo), width: pct(r.largura), height: pct(r.altura), touchAction: soDeLado ? "pan-y" : "none" }}
            onPointerDown={escolhida ? pegar : () => aoTrocarParte(i)}
            onPointerMove={escolhida ? arrastar : undefined}
            onPointerUp={soltar}
            onPointerCancel={soltar}
          />
        );
      })}
    </div>
  );
}

/** O mesmo que arrastar, para quem usa o teclado ou um leitor de tela, e o ajuste fino de todo mundo. */
function Barras({ janela, perto, aoMover }: { janela: JanelaDoQuadro; perto: number; aoMover: (j: JanelaDoQuadro) => void }) {
  const t = textos().corte.enquadramento;
  const { largura, altura } = tamanho(janela);
  const eixo = (nome: string, valor: number, folga: number, para: (v: number) => JanelaDoQuadro) =>
    folga > SEM_FOLGA ? null : (
      <Barra nome={nome} minimo={folga / 2} maximo={1 - folga / 2} valor={valor}
        dito={`${Math.round(((valor - folga / 2) / (1 - folga)) * 100)}%`} aoMudar={(v) => aoMover(para(v))} />
    );
  return (
    <div className="barras">
      {eixo(t.lados, janela.x, largura, (x) => mover(janela, { x }))}
      {eixo(t.altura, janela.y, altura, (y) => mover(janela, { y }))}
      <Barra nome={t.zoom} minimo={1} maximo={perto} valor={janela.zoom} dito={`${numero(janela.zoom)}×`} aoMudar={(zoom) => aoMover(mover(janela, { zoom }, perto))} />
    </div>
  );
}

function Barra({ nome, minimo, maximo, valor, dito, aoMudar }: {
  nome: string;
  minimo: number;
  maximo: number;
  valor: number;
  dito: string;
  aoMudar: (v: number) => void;
}) {
  return (
    <label className="barra">
      <span>{nome}</span>
      <input type="range" min={minimo} max={maximo} step={0.005} value={valor} aria-valuetext={dito} onChange={(e) => aoMudar(Number(e.target.value))} />
      <span aria-hidden="true">{dito}</span>
    </label>
  );
}

const IGUAL = 0.02;

/** Onde sobram faixas quando a imagem original aparece inteira no vídeo pronto. */
function sobra(dados: Cenas): "altura" | "lados" | "" {
  const diferenca = dados.forma / proporcaoDe(dados) - 1;
  return Math.abs(diferenca) < IGUAL ? "" : diferenca > 0 ? "altura" : "lados";
}

/** O vídeo pronto em miniatura: cada janela no lugar em que ela aparece, com o fundo desfocado atrás. */
function Previa({ cena, vista, dados, legenda = false }: { cena: CenaDoCorte; vista: CenaMudada; dados: Cenas; legenda?: boolean }) {
  const { forma } = dados;
  const emenda = vista.janelas[1]?.topo || undefined; // uma pessoa em cima da outra: a legenda vai no meio da emenda
  return (
    <span className="previa" aria-hidden="true">
      {vista.janelas.some((j) => j.altura >= 1) ? null : <img className="previa-fundo" src={cena.imagem} alt="" />}
      {vista.janelas.length ? null : <img className="previa-inteira" data-alta={sobra(dados) === "lados" || undefined} src={cena.imagem} alt="" style={{ aspectRatio: String(forma) }} />}
      {vista.janelas.map((j, i) => {
        const r = retangulo(j);
        const recorte: CSSProperties = {
          width: pct(1 / r.largura), height: pct(1 / r.altura), left: pct(-r.esquerda / r.largura), top: pct(-r.topo / r.altura),
        };
        return (
          <span key={i} className="previa-parte" style={{ top: pct(j.topo), height: pct(j.altura), left: pct(j.esquerda ?? 0), width: pct(j.largura ?? 1) }}>
            <img src={cena.imagem} alt="" style={recorte} />
          </span>
        );
      })}
      {legenda && dados.legenda ? (
        <span className="previa-legenda" data-emenda={emenda ? true : undefined} style={{ top: pct(emenda ?? dados.legenda) }}>
          {textos().corte.aparencia.legenda}
        </span>
      ) : null}
    </span>
  );
}
