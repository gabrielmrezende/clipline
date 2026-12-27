import "./exportar.css";
import { useRef, useState } from "react";
import { relogio } from "../api";
import { numero } from "../textos";
import * as api from "./api";
import { Andamento } from "./Andamento";
import { Escolha } from "./campos";
import { Creditos } from "./Escolhas";
import { doServidor } from "./frases";
import { formatoDeAntes, proporcao } from "./MeusVideos";
import { textosDoEstudio } from "./textos";
import { andando, Estado } from "./useProjeto";

interface Props {
  estado: Estado;
  aoAjustar: () => void;
  aoAproveitar: (() => void) | null;
}

const SILENCIO_LUFS = -70; // o piso da medida: o vídeo não tem som nenhum

/** O vídeo final: montar, ver o que a conferência achou e baixar. */
export function Exportar({ estado, aoAjustar, aoAproveitar }: Props) {
  const t = textosDoEstudio();
  const projeto = estado.projeto!;
  const { pronto, video, creditos, trabalho } = projeto;
  const erros = projeto.problemas.filter((p) => p.nivel === "erro");
  const exportando = andando(trabalho) && trabalho?.faz === "video";
  const tela = useRef<HTMLVideoElement>(null);
  const [qualidade, setQualidade] = useState<api.ComoExportar["qualidade"]>("normal");
  const [limite, setLimite] = useState(0);
  const exportar = () => void estado.fazer("video", [], { qualidade, ate_mb: limite });
  function ver(segundo: number) {
    if (!tela.current) return;
    tela.current.currentTime = segundo;
    tela.current.scrollIntoView?.({ block: "nearest" });
  }
  const grave = !!pronto && (!pronto.certo || pronto.achados.some((a) => a.nivel === "erro"));
  const mostrar = video ?? projeto.previa?.url;
  // A forma é a do arquivo que aparece: o formato pode ter sido trocado depois dele.
  const [medida, setMedida] = useState<{ url: string; proporcao: number } | null>(null);
  const feito = video && pronto ? pronto : projeto.linha;
  const forma = mostrar && medida?.url === mostrar ? medida.proporcao : feito ? feito.largura / feito.altura : proporcao(projeto.formato);

  const antes = formatoDeAntes(projeto);

  const comoExportar = (
    <div className="exportar-como">
      <Escolha
        nome={t.exportar.qualidade}
        valor={qualidade}
        opcoes={(["leve", "normal", "maxima"] as const).map((id) => ({ id, nome: t.exportar.qualidades[id] }))}
        aoMudar={(id) => setQualidade(id as api.ComoExportar["qualidade"])}
      />
      <Escolha
        nome={t.exportar.copia}
        ajuda={t.exportar.copiaTexto}
        valor={String(limite)}
        opcoes={[{ id: "0", nome: t.exportar.semCopia }, ...Object.entries(t.exportar.limites).map(([id, nome]) => ({ id, nome }))]}
        aoMudar={(id) => setLimite(Number(id))}
      />
    </div>
  );

  return (
    <div className="exportar">
      <section className="palco" aria-label={t.exportar.titulo}>
        <div className="palco-quadro" style={{ "--proporcao": forma } as React.CSSProperties}>
          {mostrar ? (
            <video
              ref={tela}
              key={mostrar}
              src={video ? video : `${mostrar}#t=0.6`}
              poster={projeto.capa ?? projeto.amostra ?? undefined}
              controls={!!video}
              playsInline
              preload="metadata"
              aria-label={projeto.nome}
              onLoadedMetadata={({ currentTarget: { videoWidth: w, videoHeight: h } }) => {
                if (w && h) setMedida({ url: mostrar, proporcao: w / h });
              }}
            />
          ) : null}
          <Andamento estado={estado} acao={trabalho?.faz === "video" || trabalho?.faz === "previa" ? exportar : undefined} />
        </div>
      </section>
      <div className="lateral">
        <div className="lateral-corpo">
          <h2 className="exportar-titulo" data-tom={!pronto || !pronto.atual ? undefined : grave ? "erro" : pronto.achados.length > 0 ? "aviso" : "certo"}>
            {!pronto || exportando ? t.exportar.titulo : grave ? t.exportar.comErros : pronto.achados.length > 0 ? t.exportar.comAvisos : t.exportar.certo}
          </h2>
          {!pronto || exportando ? <p className="exportar-texto">{t.exportar.texto}</p> : null}
          {antes ? (
            <p className="recado">{t.preparo.formatoAntes(t.preparo.formatos[antes][0], t.preparo.formatos[projeto.formato]?.[0] ?? projeto.formato)}</p>
          ) : null}
          {erros.length > 0 ? (
            <div className="avisos">
              <h3>{t.exportar.problemas}</h3>
              <ul>
                {erros.map((e) => (
                  <li key={e.mensagem}>{doServidor(e.mensagem)}</li>
                ))}
              </ul>
              <button type="button" onClick={aoAjustar}>
                {t.projeto.passos.ajustar}
              </button>
            </div>
          ) : null}
          {pronto && !exportando ? (
            <>
              {pronto.achados.length > 0 ? (
                <ul className="achados">
                  {pronto.achados.map((a) => (
                    <li key={a.mensagem} data-nivel={a.nivel}>
                      {doServidor(a.mensagem)}
                      {video && typeof a.segundo === "number" ? (
                        <button type="button" className="ligacao" onClick={() => ver(a.segundo!)}>
                          {t.exportar.verEm(relogio(a.segundo))}
                        </button>
                      ) : null}
                    </li>
                  ))}
                </ul>
              ) : null}
              {pronto.atual ? null : <p className="recado">{t.exportar.antigo}</p>}
              {pronto.atual ? null : comoExportar}
              <div className="exportar-acoes">
                {pronto.atual ? null : (
                  <button type="button" className="primario" disabled={estado.ocupado || erros.length > 0} onClick={exportar}>
                    {t.exportar.deNovo}
                  </button>
                )}
                <a className={pronto.atual ? "botao primario" : "botao"} href={api.arquivoDoProjeto(projeto.id, "video.mp4")} download>
                  {t.exportar.baixar}
                </a>
                {pronto.copia ? (
                  <a className="botao" href={api.arquivoDoProjeto(projeto.id, pronto.copia.arquivo)} download>
                    {t.exportar.baixarCopia(numero(Math.round(pronto.copia.bytes / 1e5) / 10))}
                  </a>
                ) : null}
                {projeto.capa ? (
                  <a className="botao" href={api.arquivoDoProjeto(projeto.id, "capa.jpg")} download>
                    {t.exportar.baixarCapa}
                  </a>
                ) : null}
              </div>
              <dl className="exportar-dados">
                <dt>{t.exportar.duracao}</dt>
                <dd>{relogio(pronto.segundos)}</dd>
                <dt>{t.exportar.tamanho}</dt>
                <dd>
                  {pronto.largura} × {pronto.altura}
                </dd>
                <dt>{t.exportar.quadros}</dt>
                <dd>{numero(pronto.fps)}</dd>
                {pronto.lufs === null ? null : (
                  <>
                    <dt>{t.exportar.volume}</dt>
                    <dd>{pronto.lufs <= SILENCIO_LUFS ? t.exportar.semSom : t.exportar.volumeDe(numero(pronto.lufs))}</dd>
                  </>
                )}
              </dl>
              {pronto.atual ? (
                <details className="exportar-outra">
                  <summary>{t.exportar.deNovo}</summary>
                  {comoExportar}
                  <button type="button" disabled={estado.ocupado || erros.length > 0} onClick={exportar}>
                    {t.exportar.deNovo}
                  </button>
                </details>
              ) : null}
              {creditos.length > 0 ? <Creditos creditos={creditos} ajuda={t.exportar.creditosTexto} /> : null}
              {aoAproveitar ? (
                <section className="seguir">
                  <h3>{t.exportar.seguir}</h3>
                  <p className="lateral-nota">{t.exportar.seguirTexto}</p>
                  <button type="button" onClick={aoAproveitar}>
                    {t.projeto.outroTipo}
                  </button>
                </section>
              ) : null}
            </>
          ) : exportando ? null : (
            <>
              {comoExportar}
              <button type="button" className="primario exportar-botao" disabled={estado.ocupado || erros.length > 0} onClick={exportar}>
                {t.exportar.exportar}
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
