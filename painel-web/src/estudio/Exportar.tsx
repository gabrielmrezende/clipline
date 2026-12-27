import "./exportar.css";
import { relogio } from "../api";
import { numero } from "../textos";
import * as api from "./api";
import { Andamento } from "./Andamento";
import { Creditos } from "./Escolhas";
import { proporcao } from "./MeusVideos";
import { textosDoEstudio } from "./textos";
import { andando, Estado } from "./useProjeto";

interface Props {
  estado: Estado;
  aoAjustar: () => void;
  aoAproveitar: (() => void) | null;
}

/** O vídeo final: montar, ver o que a conferência achou e baixar. */
export function Exportar({ estado, aoAjustar, aoAproveitar }: Props) {
  const t = textosDoEstudio();
  const projeto = estado.projeto!;
  const { pronto, video, creditos, trabalho } = projeto;
  const erros = projeto.problemas.filter((p) => p.nivel === "erro");
  const exportando = andando(trabalho) && trabalho?.faz === "video";
  const exportar = () => void estado.fazer("video");
  const grave = !!pronto && (!pronto.certo || pronto.achados.some((a) => a.nivel === "erro"));
  const mostrar = video ?? projeto.previa?.url;

  return (
    <div className="exportar">
      <section className="palco" aria-label={t.exportar.titulo}>
        <div className="palco-quadro" style={{ "--proporcao": proporcao(projeto.formato) } as React.CSSProperties}>
          {mostrar ? <video key={mostrar} src={video ? video : `${mostrar}#t=0.6`} poster={projeto.capa ?? projeto.amostra ?? undefined} controls={!!video} playsInline preload="metadata" aria-label={projeto.nome} /> : null}
          <Andamento estado={estado} acao={trabalho?.faz === "video" || trabalho?.faz === "previa" ? exportar : undefined} />
        </div>
      </section>
      <div className="lateral">
        <div className="lateral-corpo">
          <h2 className="exportar-titulo" data-tom={!pronto || !pronto.atual ? undefined : grave ? "erro" : pronto.achados.length > 0 ? "aviso" : "certo"}>
            {!pronto || exportando ? t.exportar.titulo : grave ? t.exportar.comErros : pronto.achados.length > 0 ? t.exportar.comAvisos : t.exportar.certo}
          </h2>
          {!pronto || exportando ? <p className="exportar-texto">{t.exportar.texto}</p> : null}
          {erros.length > 0 ? (
            <div className="avisos">
              <h3>{t.exportar.problemas}</h3>
              <ul>
                {erros.map((e) => (
                  <li key={e.mensagem}>{e.mensagem}</li>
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
                      {a.mensagem}
                    </li>
                  ))}
                </ul>
              ) : null}
              {pronto.atual ? null : <p className="recado">{t.exportar.antigo}</p>}
              <div className="exportar-acoes">
                {pronto.atual ? null : (
                  <button type="button" className="primario" disabled={estado.ocupado || erros.length > 0} onClick={exportar}>
                    {t.exportar.deNovo}
                  </button>
                )}
                <a className={pronto.atual ? "botao primario" : "botao"} href={api.arquivoDoProjeto(projeto.id, "video.mp4")} download>
                  {t.exportar.baixar}
                </a>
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
                    <dd>{t.exportar.volumeDe(numero(pronto.lufs))}</dd>
                  </>
                )}
              </dl>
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
            <button type="button" className="primario exportar-botao" disabled={estado.ocupado || erros.length > 0} onClick={exportar}>
              {t.exportar.exportar}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
