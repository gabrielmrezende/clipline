import "./ajuste.css";
import "./capaDoCorte.css";
import { useCallback, useEffect, useId, useState } from "react";
import { Capas, Pedido, escolherCapa, lerCapas, relogio, separarCapas } from "../api";
import { frase } from "../frase";
import { doServidor } from "../servidor";
import { textos } from "../textos";
import { useAcompanharPedido } from "../useTarefas";

interface Props {
  ep: string;
  n: string;
  /** Muda quando o corte é refeito: os quadros são lidos de novo. */
  sinal: number;
  ocupado: boolean;
}

/** Os três quadros que a esteira separou para a capa. O que a pessoa marcar vale na publicação e no pacote. */
export function CapaDoCorte({ ep, n, sinal, ocupado }: Props) {
  const t = textos().corte.capa;
  const id = useId();
  const [capas, setCapas] = useState<Capas | null>(null);
  const [pedido, setPedido] = useState<Pedido | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  const ler = useCallback(() => lerCapas(ep, n).then(setCapas), [ep, n]);
  useEffect(() => {
    let vivo = true;
    lerCapas(ep, n)
      .then((lidas) => vivo && setCapas(lidas))
      .catch(() => vivo && setCapas(null)); // sem a resposta, a seção não aparece
    return () => {
      vivo = false;
    };
  }, [ep, n, sinal]);

  const terminar = useCallback(
    (fim: Pedido | null) => {
      setPedido(null);
      if (fim && fim.estado !== "pronto") setErro(doServidor(fim.mensagem));
      ler().catch((x) => setErro(frase(x)));
    },
    [ler],
  );
  useAcompanharPedido(pedido, setPedido, terminar, () => terminar(null));

  async function separar() {
    setErro(null);
    setEnviando(true);
    try {
      setPedido(await separarCapas(ep, n));
    } catch (x) {
      setErro(frase(x));
    } finally {
      setEnviando(false);
    }
  }

  async function escolher(numero: number | null) {
    const antes = capas!;
    setErro(null);
    setCapas({ ...antes, escolhida: numero });
    try {
      setCapas(await escolherCapa(ep, n, numero));
    } catch (x) {
      setCapas(antes);
      setErro(frase(x));
    }
  }

  if (!capas) return null;
  return (
    <section className="ver-capa" aria-labelledby={`${id}-titulo`}>
      <h2 id={`${id}-titulo`}>{t.titulo}</h2>
      <p className="ver-suave">{capas.prontas ? t.ajuda : capas.mudou ? t.mudou : t.semQuadros}</p>
      {capas.prontas ? (
        <fieldset className="capa-opcoes">
          <legend className="so-leitor">{t.opcoes}</legend>
          <div className="quadros tres">
            {capas.capas.map((c) => (
              <label key={c.numero} className="quadro-opcao">
                <input type="radio" name={`${id}-capa`} checked={capas.escolhida === c.numero} onChange={() => void escolher(c.numero)} />
                <span className="quadro-opcao-imagem capa-recorte">
                  <img src={c.imagem} alt="" />
                </span>
                <span className="quadro-opcao-nome">
                  <span className="so-leitor">{t.quadro(c.numero)}</span> {relogio(c.tempo)}
                  {c.olhos === "conferir" ? <small>{t.olhos}</small> : null}
                </span>
              </label>
            ))}
          </div>
          <label className="opcao">
            <input type="radio" name={`${id}-capa`} checked={capas.escolhida === null} onChange={() => void escolher(null)} />
            {t.automatica}
          </label>
          {capas.escolhida !== null ? <p className="ver-suave">{t.vale}</p> : null}
        </fieldset>
      ) : (
        <button type="button" disabled={ocupado || enviando || pedido !== null} onClick={() => void separar()}>
          {pedido ? t.separando : t.separar}
        </button>
      )}
      <span role="status" className="so-leitor">
        {pedido ? t.separando : ""}
      </span>
      {erro ? (
        <p role="alert" className="mensagem-erro">
          {erro}
        </p>
      ) : null}
    </section>
  );
}
