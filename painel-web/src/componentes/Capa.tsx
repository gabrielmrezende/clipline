import "./fita.css";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { CorteDaFita, caminhoCorte, relogio, urlDaCapa } from "../api";
import { numero, textos } from "../textos";
import { abrirCorte } from "../transicao";
import { medidasDe, moldura } from "./formato";

const PARAR_PARA_VER_MS = 350; // passar por cima não toca nada; parar em cima mostra o corte

export const enderecoDoCorte = (ep: string, n: number) => `/episodios/${encodeURIComponent(ep)}/cortes/${n}`;

interface QuadroProps {
  ep: string;
  corte: CorteDaFita;
  /** Toca o corte sem som dentro da capa. */
  tocando?: boolean;
}

/** O quadro do corte, na proporção que o elemento de fora disser (`moldura`): a capa, o vídeo mudo por cima quando tocando, e a duração. */
export function Quadro({ ep, corte, tocando = false }: QuadroProps) {
  const [falhou, setFalhou] = useState(false);
  const [pronto, setPronto] = useState(false);
  useEffect(() => {
    if (!tocando) setPronto(false);
  }, [tocando]);
  return (
    <span className="capa-quadro" data-quadro>
      {corte.video && !falhou ? (
        <img src={urlDaCapa(ep, corte.numero, corte.video)} alt="" loading="lazy" onError={() => setFalhou(true)} />
      ) : (
        <span className="capa-numero" aria-hidden="true">
          {corte.numero}
        </span>
      )}
      {tocando && corte.video ? (
        <video
          src={`${caminhoCorte(ep, corte.numero)}/video?v=${corte.video}`}
          muted
          autoPlay
          loop
          playsInline
          tabIndex={-1}
          aria-hidden="true"
          data-pronto={pronto || undefined}
          onPlaying={() => setPronto(true)}
        />
      ) : null}
      <span className="capa-tempo">{relogio(corte.fim - corte.inicio)}</span>
    </span>
  );
}

interface Props {
  ep: string;
  corte: CorteDaFita;
  aoApontar?: (numero: number | null) => void;
}

/** Um corte na proporção dele. Parar o mouse em cima toca sem som; tocar abre. */
export function Capa({ ep, corte, aoApontar }: Props) {
  const [tocando, setTocando] = useState(false);
  const espera = useRef<ReturnType<typeof setTimeout>>();
  const navegar = useNavigate();
  const t = textos();
  const para = enderecoDoCorte(ep, corte.numero);
  const capa = corte.video ? urlDaCapa(ep, corte.numero, corte.video) : null;
  useEffect(() => () => clearTimeout(espera.current), []);

  function sair() {
    clearTimeout(espera.current);
    setTocando(false);
    aoApontar?.(null);
  }

  return (
    <Link
      to={para}
      className="capa"
      {...moldura(corte)}
      data-estado={corte.estado}
      onClick={(e) => abrirCorte(e, navegar, para, { capa, titulo: corte.titulo, ...medidasDe(corte) })}
      onPointerEnter={(e) => {
        aoApontar?.(corte.numero);
        const parado = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
        if (e.pointerType === "mouse" && corte.video && !parado) {
          espera.current = setTimeout(() => setTocando(true), PARAR_PARA_VER_MS);
        }
      }}
      onPointerLeave={sair}
      onFocus={() => aoApontar?.(corte.numero)}
      onBlur={sair}
    >
      <Quadro ep={ep} corte={corte} tocando={tocando} />
      <span className="capa-titulo">
        {corte.numero}. {corte.titulo}
      </span>
      <span className="capa-pe">
        <span className="capa-estado" title={corte.motivo || undefined}>
          {t.estados[corte.estado]}
        </span>
        {corte.nota != null ? (
          <span className="capa-nota" title={t.corte.nota(numero(corte.nota))}>
            <span className="so-leitor">{t.corte.nota(numero(corte.nota))}</span>
            <span aria-hidden="true">{numero(corte.nota)}</span>
          </span>
        ) : null}
      </span>
    </Link>
  );
}
