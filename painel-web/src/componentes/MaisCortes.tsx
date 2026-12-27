import "./maisCortes.css";
import { FormEvent, useEffect, useId, useRef, useState } from "react";
import { pararFazer, pedirMaisCortes } from "../api";
import { frase } from "../frase";
import { gravarFotos, lerFotos } from "../preferencias";
import { doServidor } from "../servidor";
import { textos } from "../textos";
import { Andando, trabalhos, useInicio } from "./Andando";
import { DesenhoDoFormato } from "./EscolhaDeFormato";

const QUANTOS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10];

/** "Mais cortes" num episódio que já tem os dele, e o andamento dele enquanto é feito. */
export function MaisCortes({ ep, montando, aoMudar }: {
  ep: string;
  /** Um corte deste episódio está sendo montado agora. */
  montando: boolean;
  /** Os cortes mudaram: a lista precisa ser lida de novo. */
  aoMudar: () => void;
}) {
  const t = textos().mais;
  const pedir = textos().pedir;
  const id = useId();
  const { dados, ler } = useInicio();
  const [aberto, setAberto] = useState(false);
  const [quantos, setQuantos] = useState(3);
  const [fotos, setFotos] = useState(lerFotos);
  const [ocupado, setOcupado] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  const episodio = dados?.episodios.find((e) => e.nome === ep);
  const formato = dados?.formatos?.find((f) => f.formato === episodio?.formato);
  const retrato = episodio && JSON.stringify(episodio.cortes.map((c) => [c.numero, c.titulo, c.estado, c.video]));
  const visto = useRef<string>();
  const avisar = useRef(aoMudar);
  avisar.current = aoMudar;
  useEffect(() => {
    if (retrato === undefined) return;
    if (visto.current !== undefined && visto.current !== retrato) avisar.current();
    visto.current = retrato;
  }, [retrato]);

  if (!dados) return null;
  const trabalho = trabalhos(dados).find((a) => a.episodio?.nome === ep || a.pedido?.episodio === ep);
  const feito = trabalho ? undefined : dados.pedidos.find((p) => p.episodio === ep && p.mais && p.estado === "pronto");
  const avisos = feito && episodio?.andamento?.pedido === feito.id ? episodio.andamento.avisos : [];
  const parado = trabalho && ["parado", "erro", "interrompido", "esperando"].includes(trabalho.estado);
  const porque = !dados.pode_fazer ? pedir.outraPasta : parado ? t.parou : trabalho ? t.fazendo : montando ? t.montando : "";

  async function clicar(acao: () => Promise<unknown>) {
    setOcupado(true);
    setErro(null);
    try {
      await acao();
      setAberto(false);
      ler();
    } catch (x) {
      setErro(frase(x));
    } finally {
      setOcupado(false);
    }
  }

  function enviar(e: FormEvent) {
    e.preventDefault();
    if (!ocupado && !porque) void clicar(() => pedirMaisCortes(ep, quantos, fotos));
  }

  return (
    <section className="mais-cortes" aria-label={t.titulo}>
      {trabalho ? (
        <ul className="trabalhos">
          <Andando trabalho={trabalho} passos={dados.passos} aoMudar={ler} />
        </ul>
      ) : null}
      {feito ? (
        <div className="mais-feito" role="status">
          {avisos.length > 0 ? (
            <ul>
              {avisos.map((a) => (
                <li key={a}>{doServidor(a)}</li>
              ))}
            </ul>
          ) : (
            <p>{t.feito}</p>
          )}
          <button type="button" className="discreto" disabled={ocupado} onClick={() => void clicar(() => pararFazer(feito.id))}>
            {t.entendi}
          </button>
        </div>
      ) : null}
      <button
        type="button"
        disabled={porque !== ""}
        aria-expanded={aberto && !porque}
        aria-controls={`${id}-pedido`}
        aria-describedby={porque ? `${id}-porque` : undefined}
        onClick={() => setAberto((a) => !a)}
      >
        {aberto && !porque ? t.fechar : t.chamar}
      </button>
      {porque ? (
        <p id={`${id}-porque`} className="mais-nota">
          {porque}
        </p>
      ) : null}
      {aberto && !porque ? (
        <form id={`${id}-pedido`} onSubmit={enviar}>
          <p className="mais-nota">{t.texto}</p>
          {formato ? (
            <p className="mais-formato">
              <DesenhoDoFormato medidas={formato} />
              <span>{t.formato(formato.formato!, doServidor(formato.descricao))}</span>
            </p>
          ) : null}
          <label className="mais-quantos">
            {t.quantos}
            <select value={quantos} onChange={(e) => setQuantos(Number(e.target.value))}>
              {QUANTOS.map((n) => (
                <option key={n} value={n}>
                  {t.n(n)}
                </option>
              ))}
            </select>
          </label>
          <label className="mais-opcao">
            <input
              type="checkbox"
              checked={fotos}
              onChange={(e) => {
                setFotos(e.target.checked);
                gravarFotos(e.target.checked);
              }}
            />
            <span>
              {pedir.fotos} <small>{pedir.fotosTexto}</small>
            </span>
          </label>
          <button type="submit" disabled={ocupado}>
            {ocupado ? t.enviando : t.fazer(quantos)}
          </button>
        </form>
      ) : null}
      {erro ? (
        <p role="alert" className="mensagem-erro">
          {erro}
        </p>
      ) : null}
    </section>
  );
}
