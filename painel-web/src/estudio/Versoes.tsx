import "./versoes.css";
import { useId, useRef, useState } from "react";
import { Andamento } from "./Andamento";
import { Icone } from "./campos";
import { proporcao } from "./MeusVideos";
import { no, textosDoEstudio } from "./textos";
import type { Skill } from "./tipos";
import type { Estado } from "./useProjeto";

/** O mesmo vídeo em dois ou três estilos, lado a lado. */
export function Versoes({ estado, skill, maximo }: { estado: Estado; skill: Skill; maximo: number }) {
  const t = textosDoEstudio();
  const id = useId();
  const projeto = estado.projeto!;
  const atual = projeto.preset || skill.presets[0]?.id;
  const [quais, setQuais] = useState<string[]>(() => {
    const antes = projeto.versoes.map((v) => v.preset).filter((p) => skill.presets.some((s) => s.id === p));
    return antes.length > 1 ? antes : [atual, ...skill.presets.map((p) => p.id).filter((p) => p !== atual)].slice(0, maximo);
  });
  const [comSom, setComSom] = useState<string | null>(null);
  const [tocando, setTocando] = useState(false);
  const videos = useRef(new Map<string, HTMLVideoElement>());
  const nome = (preset: string) => no(skill.presets.find((p) => p.id === preset)?.nome) || preset;
  const montar = () => void estado.fazer("versoes", quais);
  const feitas = projeto.versoes.length > 0;

  function tocar() {
    const todos = [...videos.current.values()];
    if (tocando) return todos.forEach((v) => v.pause());
    setComSom((s) => s ?? projeto.versoes[0]?.preset ?? null);
    const de = todos.every((v) => v.ended || v.currentTime >= v.duration - 0.1) ? 0 : Math.min(...todos.map((v) => v.currentTime));
    todos.forEach((v) => {
      v.currentTime = de;
      v.play()?.catch(() => {});
    });
  }

  return (
    <div className="comparar">
      <div className="comparar-topo">
        <div>
          <h2>{t.versoes.titulo}</h2>
          <p>{t.versoes.texto}</p>
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            montar();
          }}
        >
          <fieldset disabled={estado.ocupado}>
            <legend>{t.versoes.quais(maximo)}</legend>
            {skill.presets.map((p) => {
              const marcada = quais.includes(p.id);
              return (
                <label key={p.id}>
                  <input
                    type="checkbox"
                    checked={marcada}
                    disabled={!marcada && quais.length >= maximo}
                    aria-describedby={`${id}-regra`}
                    onChange={() => setQuais((q) => (marcada ? q.filter((x) => x !== p.id) : [...q, p.id]))}
                  />
                  <span>{no(p.nome)}</span>
                </label>
              );
            })}
          </fieldset>
          <div className="comparar-pedir">
            <button type="submit" disabled={estado.ocupado || quais.length < 2}>
              {feitas ? t.versoes.remontar(quais.length) : t.versoes.montar(quais.length)}
            </button>
            <span id={`${id}-regra`}>{quais.length < 2 ? t.versoes.minimo : quais.length >= maximo && skill.presets.length > maximo ? t.versoes.maximo(maximo) : ""}</span>
          </div>
        </form>
      </div>
      <div className="comparar-palco">
        {feitas ? (
          <button type="button" className="comparar-tocar" disabled={estado.ocupado} onClick={tocar}>
            <Icone nome={tocando ? "pausar" : "tocar"} />
            {tocando ? t.versoes.pausarTodas : t.versoes.tocarTodas}
          </button>
        ) : null}
        <ul style={{ "--proporcao": proporcao(projeto.formato), "--quantas": feitas ? projeto.versoes.length : quais.length } as React.CSSProperties}>
          {feitas
            ? projeto.versoes.map((v) => (
                <li key={v.preset}>
                  <video
                    ref={(el) => {
                      if (el) videos.current.set(v.preset, el);
                      else videos.current.delete(v.preset);
                    }}
                    src={`${v.url}#t=0.6`}
                    playsInline
                    preload="metadata"
                    muted={comSom !== v.preset}
                    aria-label={nome(v.preset)}
                    onPlay={() => setTocando(true)}
                    onPause={() => setTocando([...videos.current.values()].some((x) => !x.paused))}
                  />
                  <div className="versao-pe">
                    <h3>{nome(v.preset)}</h3>
                    <button type="button" className="so-icone" aria-pressed={comSom === v.preset} aria-label={t.versoes.ouvir(nome(v.preset))} onClick={() => setComSom(v.preset)}>
                      <Icone nome={comSom === v.preset ? "som" : "mudo"} />
                    </button>
                  </div>
                  {v.preset === atual ? (
                    <p className="versao-atual">
                      <Icone nome="certo" tamanho={18} /> {t.versoes.atual}
                    </p>
                  ) : (
                    <button type="button" className="amarelo" disabled={estado.ocupado} onClick={() => void estado.escolher(v.preset)}>
                      {t.versoes.ficar}
                    </button>
                  )}
                </li>
              ))
            : skill.presets
                .filter((p) => quais.includes(p.id))
                .map((p) => (
                  // O lugar de cada versão, antes de ela existir: a que já está montada aparece de verdade.
                  <li key={p.id}>
                    {p.id === atual && projeto.previa ? (
                      <video src={projeto.previa.url} poster={projeto.amostra ?? undefined} playsInline muted preload="none" aria-label={nome(p.id)} />
                    ) : (
                      <div className="versao-lugar">{no(p.descricao)}</div>
                    )}
                    <div className="versao-pe">
                      <h3>{nome(p.id)}</h3>
                    </div>
                  </li>
                ))}
        </ul>
        <Andamento estado={estado} acao={quais.length > 1 ? montar : undefined} />
      </div>
    </div>
  );
}
