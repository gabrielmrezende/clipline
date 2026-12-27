import "./ajustar.css";
import { useEffect, useRef, useState } from "react";
import { Andamento } from "./Andamento";
import { CamposDoItem } from "./CamposDoItem";
import { Icone } from "./campos";
import { Escolhas } from "./Escolhas";
import { Fita } from "./Fita";
import { achar, fimDe } from "./linha";
import { Palco, useTocador } from "./Palco";
import { Partes } from "./Partes";
import { useRetratos } from "./retratos";
import { textosDoEstudio } from "./textos";
import type { Campos, ItemCru, Linha, Mudanca, Opcoes, Projeto } from "./tipos";
import { useMedida } from "./useLeitura";
import type { Estado } from "./useProjeto";

interface Props {
  estado: Estado;
  opcoes: Opcoes | null;
  aoExportar: () => void;
}

export function Ajustar(props: Props) {
  // Quem chama só abre esta parte quando há proposta.
  return props.estado.linha ? <Mesa {...props} linha={props.estado.linha} /> : null;
}

/** O que toca no monitor: a prévia ou, enquanto não há uma em dia, o vídeo já exportado com esta mesma edição. */
function useMostra({ previa, pronto, video }: Projeto): Projeto["previa"] {
  const servia = useRef<string | null>(null);
  if (pronto?.atual && video) servia.current = video;
  if (previa?.atual) return previa;
  if (pronto?.atual && video) return { url: video, atual: true };
  return previa ?? (servia.current ? { url: servia.current, atual: false } : null);
}

/** A mesa: o vídeo, a fita embaixo e a folha ao lado. */
function Mesa({ estado, opcoes, aoExportar, linha }: Props & { linha: Linha }) {
  const t = textosDoEstudio();
  const projeto = estado.projeto!;
  const larga = useMedida("(min-width: 760px)");
  const [escolhido, setEscolhido] = useState<string | null>(null);
  const [dito, setDito] = useState("");
  const tocador = useTocador(linha);
  const { retratos, som, mapa } = useRetratos(projeto.id, projeto.previa, linha, estado.ocupado);
  const mostra = useMostra(projeto);
  const achado = achar(linha, escolhido);
  const desligado = estado.ocupado;
  const folha = useRef<HTMLDivElement>(null);
  const naFolha = useRef(false);

  // O item saiu (tirado ou desfeito): a folha volta para as escolhas.
  useEffect(() => {
    if (escolhido && !achado) setEscolhido(null);
  }, [escolhido, achado]);
  useEffect(() => {
    folha.current?.scrollTo?.({ top: 0 });
    // O botão apertado na folha saiu junto com ela: o teclado continua no começo do que entrou no lugar, e não no alto da página.
    if (document.activeElement === document.body && naFolha.current) folha.current?.querySelector<HTMLElement>("h2")?.focus();
    naFolha.current = false;
  }, [escolhido]);

  const mudar = (...mudancas: Mudanca[]) => void estado.mudar(...mudancas);
  const ajustar = (id: string, campos: Campos, logo = false) => estado.ajustar(id, campos, logo);
  const atualizar = () => void estado.fazer("previa");

  function abrir(item: ItemCru | null) {
    naFolha.current = larga && !!folha.current?.contains(document.activeElement);
    setEscolhido(item?.id ?? null);
    if (item && (tocador.quadro < item.inicio || tocador.quadro >= fimDe(item))) {
      tocador.ir(item.inicio + Math.min(Math.round(linha.fps * 0.4), Math.floor(item.duracao / 2)));
    }
  }

  const voltar = useRef({ desfazer: () => {}, refazer: () => {} });
  voltar.current = {
    desfazer: () => void (projeto.pode_desfazer || estado.mexendo ? estado.desfazer().then((certo) => certo && setDito(t.desfazer.desfeito)) : null),
    refazer: () => void (projeto.pode_refazer ? estado.refazer().then((certo) => certo && setDito(t.desfazer.refeito)) : null),
  };
  useEffect(() => {
    if (desligado) return;
    const teclas = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey) || e.altKey) return;
      // Dentro de um campo de texto, o Ctrl+Z é do que está sendo escrito.
      const alvo = e.target as HTMLElement | null;
      if (alvo?.closest?.('textarea, input:not([type="range"], [type="radio"], [type="checkbox"], [type="color"]), dialog')) return;
      const tecla = e.key.toLowerCase();
      if (tecla === "z" || tecla === "y") {
        e.preventDefault();
        if (tecla === "y" || e.shiftKey) voltar.current.refazer();
        else voltar.current.desfazer();
      }
    };
    window.addEventListener("keydown", teclas);
    return () => window.removeEventListener("keydown", teclas);
  }, [desligado]);

  const campos = achado ? (
    <CamposDoItem
      key={achado.item.id}
      achado={achado}
      linha={linha}
      opcoes={opcoes}
      decisao={projeto.decisoes.find((d) => d.id === achado.item.id)}
      desligado={desligado || !!achado.trilha.trancada}
      aoAjustar={(novos, logo) => ajustar(achado.item.id, novos, logo)}
      aoFechar={larga ? () => abrir(null) : undefined}
    />
  ) : null;
  const escolhas = <Escolhas projeto={projeto} agente={opcoes?.agente ?? ""} aoIr={(id) => abrir(achar(linha, id)?.item ?? null)} />;

  return (
    <div className="mesa" data-deitado={linha.largura > linha.altura || undefined} data-em-pe={linha.largura / linha.altura < 0.7 || undefined} style={{ "--proporcao": linha.largura / linha.altura } as React.CSSProperties}>
      <Palco
        projeto={projeto}
        previa={mostra}
        linha={linha}
        tocador={tocador}
        vez={estado.vez}
        mexendo={estado.mexendo}
        selecionado={achado}
        ocupado={estado.ocupado}
        aoMoverCaixa={(caixa) => achado && !achado.trilha.trancada && ajustar(achado.item.id, { caixa })}
        aoAtualizar={atualizar}
      >
        <Andamento estado={estado} acao={atualizar} />
      </Palco>
      {larga ? (
        <Fita
          linha={linha}
          tocador={tocador}
          escolhido={escolhido}
          aoEscolher={setEscolhido}
          aoAjustar={(id, novos) => ajustar(id, novos, true)}
          aoMudar={mudar}
          desligado={desligado}
          retratos={retratos}
          som={som}
          mapa={mapa}
        />
      ) : null}
      <div className="lateral" ref={folha}>
        <div className="lateral-corpo">
          {larga ? null : (
            <Partes
              linha={linha}
              quadro={tocador.quadro}
              escolhido={escolhido}
              desligado={desligado}
              retratos={retratos}
              mapa={mapa}
              aoEscolher={abrir}
              aoMudar={mudar}
              campos={campos}
            />
          )}
          {larga && campos ? campos : escolhas}
        </div>
        <div className="lateral-pe">
          <div className="voltas">
            <button type="button" className="so-icone" aria-label={t.desfazer.desfazer} title={`${t.desfazer.desfazer} (Ctrl+Z)`} disabled={desligado || !(projeto.pode_desfazer || estado.mexendo)} onClick={() => voltar.current.desfazer()}>
              <Icone nome="desfazer" />
            </button>
            <button type="button" className="so-icone" aria-label={t.desfazer.refazer} title={`${t.desfazer.refazer} (Ctrl+Shift+Z)`} disabled={desligado || !projeto.pode_refazer} onClick={() => voltar.current.refazer()}>
              <Icone nome="refazer" />
            </button>
          </div>
          <button type="button" className="primario" onClick={aoExportar}>
            {t.projeto.passos.exportar}
          </button>
        </div>
      </div>
      <p className="so-leitor" role="status">
        {dito}
      </p>
    </div>
  );
}
