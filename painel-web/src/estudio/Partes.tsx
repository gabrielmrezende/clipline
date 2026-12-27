import { ReactNode, useEffect, useId, useRef, useState } from "react";
import { BotoesDaTrilha } from "./BotoesDaTrilha";
import { Icone } from "./campos";
import { nomeDoItem } from "./Fita";
import { campo, fimDe, naOrdemDaTela, nomeDaTrilha, podeDividir, tempo, tirar } from "./linha";
import { Retratos, Pedaco, segundoNaPrevia } from "./retratos";
import { textosDoEstudio } from "./textos";
import type { ItemCru, Linha, Mudanca } from "./tipos";

interface Props {
  linha: Linha;
  quadro: number;
  escolhido: string | null;
  desligado: boolean;
  retratos: Retratos | null;
  mapa: Pedaco[];
  aoEscolher: (item: ItemCru | null) => void;
  aoMudar: (...mudancas: Mudanca[]) => void;
  /** Os campos do item, abertos embaixo da linha dele. */
  campos: ReactNode;
}

/** A linha do tempo no celular: uma trilha de cada vez, em lista. Tocar numa parte leva o vídeo até ela e abre os ajustes. */
export function Partes({ linha, quadro, escolhido, desligado, retratos, mapa, aoEscolher, aoMudar, campos }: Props) {
  const t = textosDoEstudio();
  const id = useId();
  // Aqui a ordem é a da leitura, e não a das camadas: o vídeo vem na frente.
  const trilhas = naOrdemDaTela(linha).sort((a, b) => Number(b.papel === "principal") - Number(a.papel === "principal"));
  const daEscolhida = trilhas.find((x) => x.itens.some((i) => i.id === escolhido));
  const [vista, setVista] = useState<string | null>(null);
  const trilha = trilhas.find((x) => x.id === vista) ?? daEscolhida ?? trilhas.find((x) => x.papel === "principal") ?? trilhas[0];
  const aberta = useRef<HTMLLIElement>(null);
  // Os ajustes abrem embaixo da parte: ela sobe até o vídeo para eles caberem na tela.
  useEffect(() => {
    if (escolhido) aberta.current?.scrollIntoView?.({ block: "start", behavior: "smooth" });
  }, [escolhido]);
  if (!trilha) return null;
  const v = t.geral.virgula;
  return (
    <section className="partes" aria-label={t.fita.lista}>
      <fieldset className="partes-quais">
        <legend className="so-leitor">{t.fita.qual}</legend>
        {trilhas.map((x) => (
          <label key={x.id}>
            <input
              type="radio"
              name={id}
              checked={x === trilha}
              onChange={() => {
                setVista(x.id);
                aoEscolher(null);
              }}
            />
            <span>
              {nomeDaTrilha(x)} <small>{x.itens.length}</small>
            </span>
          </label>
        ))}
      </fieldset>
      <BotoesDaTrilha trilha={trilha} desligado={desligado} aoMudar={aoMudar} />
      <ol>
        {trilha.itens.map((item) => {
          const aberto = item.id === escolhido;
          const agora = quadro >= item.inicio && quadro < fimDe(item);
          return (
            <li key={item.id} ref={aberto ? aberta : undefined} data-aberto={aberto || undefined} data-agora={agora || undefined}>
              <button type="button" className="parte" aria-expanded={aberto} onClick={() => aoEscolher(aberto ? null : item)}>
                {trilha.papel === "principal" && retratos ? (
                  <span
                    className="parte-foto"
                    aria-hidden="true"
                    style={{
                      backgroundImage: `url(${retratos.tira})`,
                      backgroundSize: `${retratos.quantos * 100}% 100%`,
                      backgroundPosition: `${(Math.min(retratos.quantos - 1, Math.floor(segundoNaPrevia(mapa, item, Math.floor(item.duracao / 2), linha.fps) / retratos.passo)) / Math.max(1, retratos.quantos - 1)) * 100}% 0`,
                    }}
                  />
                ) : null}
                <span className="parte-tempo">{tempo(item.inicio / linha.fps, v)}</span>
                <span className="parte-nome">{nomeDoItem(trilha, item)}</span>
                {campo<boolean>(trilha.tipo, item, "trava") ? <Icone nome="trava" tamanho={16} /> : null}
                {campo<string>(trilha.tipo, item, "quem") === "pessoa" ? <span className="item-seu" aria-label={t.fita.seu} role="img" /> : null}
              </button>
              {aberto ? (
                <div className="parte-aberta">
                  <div className="parte-acoes">
                    <button type="button" disabled={desligado || trilha.trancada || !podeDividir(item, quadro)} onClick={() => aoMudar({ faz: "dividir", id: item.id, quadro: quadro - item.inicio })}>
                      <Icone nome="dividir" /> {t.fita.dividir}
                    </button>
                    <button type="button" disabled={desligado || trilha.trancada} onClick={() => aoMudar(tirar({ trilha, item }))}>
                      <Icone nome="tirar" /> {t.fita.tirar}
                    </button>
                  </div>
                  {campos}
                </div>
              ) : null}
            </li>
          );
        })}
      </ol>
    </section>
  );
}
