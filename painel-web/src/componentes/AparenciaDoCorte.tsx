import "./aparenciaDoCorte.css";
import { useEffect, useId, useState } from "react";
import { Aparencia, lerAparencia } from "../api";
import { frase } from "../frase";
import { textos } from "../textos";
import { Ajuste } from "./Ajuste";
import { EsqueletoLinhas } from "./Esqueleto";

const ESPERA_MS = 250; // quem toca três vezes em "Maior" não pede três rodadas de amostras
const PASSOS = [
  ["legenda-maior", "legenda-menor"],
  ["legenda-mais-alta", "legenda-mais-baixa"],
] as const;

interface Props {
  ep: string;
  n: string;
  sinal: number;
  ocupado: boolean;
  aoMontar: (botoes: string[]) => void;
}

/** O estilo do corte: cada opção desenhada num quadro dele mesmo, antes de montar qualquer coisa. */
export function AparenciaDoCorte(props: Props) {
  return (
    <Ajuste titulo={textos().corte.aparencia.titulo}>
      <Opcoes key={props.sinal} {...props} />
    </Ajuste>
  );
}

function Opcoes({ ep, n, ocupado, aoMontar }: Props) {
  const t = textos().corte.aparencia;
  const id = useId();
  const [dados, setDados] = useState<Aparencia | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [estilo, setEstilo] = useState<string | null>(null);
  /** Quantos toques, para mais ou para menos, no tamanho e na altura da legenda. */
  const [passos, setPassos] = useState<[number, number]>([0, 0]);
  const [gancho, setGancho] = useState<boolean | null>(null);
  const [desenhando, setDesenhando] = useState(false);

  const ajustes = [
    ...passos.flatMap((quantos, i) => Array.from({ length: Math.abs(quantos) }, () => PASSOS[i][quantos > 0 ? 0 : 1])),
    ...(gancho === null ? [] : [gancho ? "com-gancho" : "sem-gancho"]),
  ];
  const pedido = ajustes.join(" ");

  useEffect(() => {
    let vivo = true;
    setDesenhando(true);
    const espera = setTimeout(
      () => {
        lerAparencia(ep, n, pedido ? pedido.split(" ") : [])
          .then((lida) => vivo && (setDados(lida), setErro(null)))
          .catch((x) => vivo && setErro(frase(x)))
          .finally(() => vivo && setDesenhando(false));
      },
      pedido ? ESPERA_MS : 0,
    );
    return () => {
      vivo = false;
      clearTimeout(espera);
    };
  }, [ep, n, pedido]);

  const alerta = erro ? (
    <p role="alert" className="mensagem-erro">
      {erro}
    </p>
  ) : null;
  if (!dados) return alerta ?? <EsqueletoLinhas rotulo={t.carregando} linhas={3} />;

  const escolhido = dados.estilos.find((e) => e.nome === estilo) ?? dados.estilos.find((e) => e.nome === dados.em_uso) ?? dados.estilos[0];
  const botoes = [...(escolhido.nome === dados.em_uso ? [] : [`estilo-${escolhido.nome}`]), ...ajustes];
  const mudou = botoes.length > 0;

  const tocar = (i: number, sentido: 1 | -1) => setPassos((p) => (i ? [p[0], p[1] + sentido] : [p[0] + sentido, p[1]]));

  return (
    <>
      <p className="ver-suave">
        {t.ajuda} {dados.tem_video ? "" : t.semVideo}
      </p>
      <fieldset className="quadros quatro" aria-busy={desenhando}>
        <legend className="so-leitor">{t.estilo}</legend>
        {dados.estilos.map((e) => (
          <label key={e.nome} className="quadro-opcao">
            <input type="radio" name={`${id}-estilo`} checked={e.nome === escolhido.nome} onChange={() => setEstilo(e.nome)} />
            <span className="quadro-opcao-imagem">
              <img src={e.imagem} alt={t.amostra(t.estilos[e.nome] ?? e.nome)} />
            </span>
            <span className="quadro-opcao-nome">
              {t.estilos[e.nome] ?? e.nome}
              {e.nome === dados.em_uso ? <small>{t.emUso}</small> : null}
            </span>
          </label>
        ))}
      </fieldset>
      <div className="aparencia-legenda" role="group" aria-labelledby={`${id}-legenda`}>
        <span id={`${id}-legenda`}>{t.legenda}</span>
        {PASSOS.map((par, i) => (
          <span key={par[0]} className="aparencia-par">
            {par.map((passo, k) => (
              <button key={passo} type="button" disabled={!escolhido.pode.includes(passo)} onClick={() => tocar(i, k ? -1 : 1)}>
                {t.passos[passo]}
              </button>
            ))}
          </span>
        ))}
      </div>
      {dados.gancho ? (
        <label className="opcao aparencia-gancho">
          <input type="checkbox" checked={gancho ?? escolhido.gancho} onChange={(e) => setGancho(e.target.checked)} />
          <span>
            {t.gancho} <q>{dados.gancho.replace(/^["“](.*)["”]$/, "$1")}</q>
            {escolhido.gancho && escolhido.cabe === false ? <small>{t.semLugar}</small> : null}
          </span>
        </label>
      ) : null}
      {alerta}
      <div className="ajuste-fim">
        <button type="button" className="primario" disabled={ocupado || desenhando || !mudou || escolhido.igual} onClick={() => aoMontar(botoes)}>
          {t.montar}
        </button>
        {mudou ? (
          <button
            type="button"
            className="discreto"
            onClick={() => {
              setEstilo(null);
              setPassos([0, 0]);
              setGancho(null);
            }}
          >
            {t.desfazer}
          </button>
        ) : (
          <p className="ver-suave">{t.igual}</p>
        )}
      </div>
    </>
  );
}
