import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { frase } from "../frase";
import * as api from "./api";
import { Icone } from "./campos";
import { no, textosDoEstudio } from "./textos";
import type { Projeto, Resumo, Skill } from "./tipos";
import { andando } from "./useProjeto";

const ESPERA_ANDANDO_MS = 2000;

/** Em que pé está, em poucas palavras. */
export function situacao(p: Resumo): { texto: string; tom: "" | "andando" | "erro" | "pronto" } {
  const t = textosDoEstudio().meus;
  const { trabalho } = p;
  if (trabalho && andando(trabalho)) {
    const parte = trabalho.quanto > 0 ? `${Math.round(trabalho.quanto * 100)}%` : "";
    return { texto: trabalho.estado === "na fila" ? t.naFila : t.fazendo(parte), tom: "andando" };
  }
  if (trabalho?.estado === "erro") return { texto: t.deuErro, tom: "erro" };
  if (trabalho?.estado === "parado") return { texto: t.parou, tom: "erro" };
  return { texto: t.etapas[p.etapa] ?? "", tom: p.etapa === "exportado" ? "pronto" : p.etapa === "sem skill" ? "erro" : "" };
}

/** A parte do vídeo onde a pessoa continua. */
export const ondeContinuar = (p: Resumo) =>
  p.etapa === "exportado" ? "?parte=exportar" : p.etapa === "proposta" ? "?parte=ajustar" : "";

export const proporcao = (formato: string) => {
  const [w, h] = formato.split(":").map(Number);
  return w > 0 && h > 0 ? w / h : 9 / 16;
};

/** O formato em que o vídeo está montado, quando a pessoa já escolheu outro: ele só vale depois de montar de novo. */
export function formatoDeAntes({ linha, formato }: Pick<Projeto, "linha" | "formato">): string | null {
  if (!linha) return null;
  const montado = linha.largura / linha.altura;
  if (Math.abs(proporcao(formato) - montado) < 0.01) return null;
  return Object.keys(textosDoEstudio().preparo.formatos).find((f) => Math.abs(proporcao(f) - montado) < 0.01) ?? null;
}

interface Apagado {
  nome: string;
  voltar: string;
}

/** Os vídeos feitos aqui, do mais novo para o mais antigo. Enquanto algum é montado, a lista se atualiza. */
export function useVideos() {
  const [videos, setVideos] = useState<Resumo[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const ler = useCallback(async () => {
    try {
      setVideos(await api.lerProjetos());
      setErro(null);
    } catch (x) {
      setErro(frase(x));
    }
  }, []);
  useEffect(() => {
    void ler();
  }, [ler]);
  useEffect(() => {
    if (!videos?.some((v) => andando(v.trabalho))) return;
    const espera = setTimeout(() => void ler(), ESPERA_ANDANDO_MS);
    return () => clearTimeout(espera);
  }, [videos, ler]);
  return { videos, setVideos, erro, setErro, ler };
}

export function MeusVideos({ skills }: { skills: Skill[] | null }) {
  const t = textosDoEstudio();
  const { videos, setVideos, erro, setErro, ler } = useVideos();
  const lugar = useLocation();
  // Quem apagou de dentro do vídeo cai aqui, com o mesmo desfazer.
  const deLa = (lugar.state as { apagado?: Apagado } | null)?.apagado ?? null;
  const [apagado, setApagado] = useState<Apagado | null>(deLa);
  const [aviso, setAviso] = useState("");
  const titulo = useRef<HTMLHeadingElement>(null);
  // "Ver todos os vídeos", no Início, chega direto nesta lista, depois que as duas partes da página carregaram.
  const chegou = lugar.hash === "#meus-videos" && !!skills && !!videos;
  useEffect(() => {
    if (chegou) titulo.current?.scrollIntoView?.();
  }, [chegou]);

  async function apagar(video: Resumo) {
    try {
      const { voltar } = await api.apagarProjeto(video.id);
      setVideos((lista) => lista?.filter((v) => v.id !== video.id) ?? null);
      setApagado({ nome: video.nome, voltar });
      setAviso("");
      setErro(null);
    } catch (x) {
      setErro(frase(x));
    }
  }
  async function desfazer() {
    if (!apagado) return;
    try {
      await api.voltarDaLixeira(apagado.voltar);
      setAviso(t.meus.voltou(apagado.nome));
      setApagado(null);
      await ler();
    } catch (x) {
      setErro(frase(x));
    }
  }

  return (
    <section className="meus" aria-labelledby="meus-videos">
      <h2 id="meus-videos" ref={titulo}>{t.meus.titulo}</h2>
      {erro ? (
        <p role="alert" className="mensagem-erro">
          {erro}{" "}
          <button type="button" className="discreto" onClick={() => void ler()}>
            {t.geral.tentar}
          </button>
        </p>
      ) : null}
      {videos?.length === 0 && !apagado ? <p className="meus-vazio">{t.meus.vazio}</p> : null}
      {!videos && !erro ? (
        <div className="contato" aria-hidden="true">
          {[9 / 16, 16 / 9, 9 / 16].map((p, i) => (
            <span key={i} className="osso contato-osso" style={{ "--proporcao": p } as React.CSSProperties} />
          ))}
        </div>
      ) : null}
      {videos && videos.length > 0 ? (
        <ul className="contato">
          {videos.map((v) => (
            <Video key={v.id} video={v} skill={skills?.find((s) => s.id === v.skill)} aoApagar={() => void apagar(v)} />
          ))}
        </ul>
      ) : null}
      <div role="status" className={apagado ? "desfeito" : "so-leitor"}>
        {apagado ? (
          <>
            <span>{t.meus.apagado(apagado.nome)}</span>
            <button type="button" onClick={() => void desfazer()}>
              {t.meus.desfazer}
            </button>
            <button type="button" className="so-icone" aria-label={t.geral.fechar} onClick={() => setApagado(null)}>
              <Icone nome="fechar" />
            </button>
          </>
        ) : (
          aviso
        )}
      </div>
    </section>
  );
}

export function Video({ video, skill, aoApagar }: { video: Resumo; skill: Skill | undefined; aoApagar?: () => void }) {
  const t = textosDoEstudio();
  const { texto, tom } = situacao(video);
  const ocupado = andando(video.trabalho);
  const capa = video.capa ?? video.amostra;
  const [semCapa, setSemCapa] = useState<string | null>(null);
  // Trocar o formato não refaz a capa: até montar de novo, o quadro tem a forma da capa, e ninguém sai cortado.
  const [daCapa, setDaCapa] = useState<{ url: string; proporcao: number } | null>(null);
  const forma = capa && daCapa?.url === capa ? daCapa.proporcao : proporcao(video.formato);
  return (
    <li style={{ "--proporcao": forma } as React.CSSProperties}>
      <Link to={`/criar/${encodeURIComponent(video.id)}${ondeContinuar(video)}`} aria-label={`${t.meus.continuar(video.nome)}. ${texto}`}>
        <span className="contato-quadro">
          {capa && semCapa !== capa ? (
            <img
              src={capa}
              alt=""
              loading="lazy"
              onLoad={({ currentTarget: { naturalWidth: w, naturalHeight: h } }) => {
                // Um ou dois pixels de arredondamento não contam.
                if (h > 0 && Math.abs(w / h / proporcao(video.formato) - 1) > 0.03) setDaCapa({ url: capa, proporcao: w / h });
              }}
              onError={() => setSemCapa(capa)}
            />
          ) : (
            <span className="contato-sem">{skill ? no(skill.nome) : ""}</span>
          )}
          {ocupado ? <span className="contato-barra" style={{ "--quanto": video.trabalho?.quanto ?? 0 } as React.CSSProperties} /> : null}
        </span>
      </Link>
      <div className="contato-pe">
        <div>
          <h3>{video.nome}</h3>
          <p data-tom={tom || undefined}>{texto}</p>
        </div>
        {aoApagar ? (
          <button type="button" className="discreto so-icone" aria-label={`${t.meus.apagar} ${video.nome}`} title={t.meus.apagar} disabled={ocupado} onClick={aoApagar}>
            <Icone nome="tirar" />
          </button>
        ) : null}
      </div>
    </li>
  );
}
