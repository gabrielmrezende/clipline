import "./fotosDoCorte.css";
import { useCallback, useEffect, useState } from "react";
import { ListaMomentos, Momento, alterarMomento, lerMomentos, relogio, urlImagem } from "../api";
import { frase } from "../frase";
import { doServidor } from "../servidor";
import { textos } from "../textos";
import { Ajuste } from "./Ajuste";
import { EsqueletoLinhas } from "./Esqueleto";

interface Props {
  ep: string;
  n: string;
  sinal: number;
  ocupado: boolean;
  /** Uma imagem saiu ou voltou: o corte precisa ser lido de novo, porque só dá para aprovar depois de montar. */
  aoMudar: () => void;
  aoMontar: () => void;
}

/** As imagens que a esteira pôs no corte, por que cada uma, e os momentos em que nenhuma serviu. */
export function FotosDoCorte(props: Props) {
  return (
    <Ajuste titulo={textos().corte.fotos.titulo}>
      <Lista key={props.sinal} {...props} />
    </Ajuste>
  );
}

/** Por que o momento está sem imagem: o que o agente escreveu ou, se nada foi descartado, o passo que falta. */
function porQueSem(m: Momento): string {
  const { falta } = textos().corte.fotos;
  if (m.motivo) return doServidor(m.motivo);
  if (m.tipo === "ia") return falta.aprovar;
  return m.escolhas.length ? falta.baixar : falta.achar;
}

const arquivoDe = (m: Momento) => m.no_video || m.prontas?.[0] || null;

/** "momento-2-1.jpg" é a primeira das escolhas do momento; dela vêm o autor e a licença. */
function creditoDe(m: Momento, arquivo: string) {
  const posicao = Number(/-(\d+)\.\w+$/.exec(arquivo)?.[1] ?? 0);
  return m.tipo === "foto" ? m.candidatas[(m.escolhas[posicao - 1] ?? 0) - 1] : undefined;
}

function Lista({ ep, n, ocupado, aoMudar, aoMontar }: Props) {
  const t = textos().corte.fotos;
  const [dados, setDados] = useState<ListaMomentos | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [mudando, setMudando] = useState<string | null>(null);

  const ler = useCallback(() => lerMomentos(ep, n).then(setDados), [ep, n]);
  useEffect(() => {
    let vivo = true;
    lerMomentos(ep, n)
      .then((lidos) => vivo && setDados(lidos))
      .catch((x) => vivo && setErro(frase(x)));
    return () => {
      vivo = false;
    };
  }, [ep, n]);

  async function mudar(m: Momento) {
    setMudando(m.chave);
    setErro(null);
    try {
      const { momento, versao, montagem_desatualizada } = await alterarMomento(ep, n, m.chave, dados!.versao, { descartar: !m.descartar });
      setDados((d) => d && { ...d, versao, montagem_desatualizada, momentos: d.momentos.map((x) => (x.chave === m.chave ? momento : x)) });
      aoMudar();
    } catch (x) {
      setErro(frase(x));
      ler().catch(() => undefined); // outra aba pode ter mudado o arquivo: a próxima tentativa usa a versão certa
    } finally {
      setMudando(null);
    }
  }

  const alerta = erro ? (
    <p role="alert" className="mensagem-erro">
      {erro}
    </p>
  ) : null;
  if (!dados) return alerta ?? <EsqueletoLinhas rotulo={t.carregando} linhas={3} />;
  const comImagem = dados.momentos.filter(arquivoDe);
  const semImagem = dados.momentos.filter((m) => !arquivoDe(m) && (m.motivo || !m.descartar));
  if (!comImagem.length && !semImagem.length) return <p className="ver-suave">{t.nenhuma}</p>;
  const pendente = Boolean(dados.montagem_desatualizada);

  return (
    <>
      {comImagem.length ? (
        <ul className="fotos-do-corte">
          {comImagem.map((m) => {
            const arquivo = arquivoDe(m)!;
            const foto = creditoDe(m, arquivo);
            return (
              <li key={m.chave} data-fora={m.descartar || undefined}>
                <img src={urlImagem(ep, n, arquivo)} alt={m.vejo || m.nome} loading="lazy" />
                <div>
                  <p className="foto-nome">
                    {m.nome} <span>{relogio(m.inicio_tela ?? m.inicio)}</span>
                  </p>
                  {m.combina ? <p>{m.combina}</p> : null}
                  <p className="ver-suave">{t.fala(m.fala)}</p>
                  <p className="ver-suave">{m.tipo === "ia" ? t.ia : foto ? t.credito(foto.autor ?? "", foto.licenca ?? "") : null}</p>
                  <button type="button" disabled={ocupado || mudando !== null} onClick={() => void mudar(m)}>
                    {m.descartar ? t.por : t.tirar}
                    <span className="so-leitor">: {m.nome}</span>
                  </button>
                </div>
              </li>
            );
          })}
        </ul>
      ) : (
        <p className="ver-suave">{t.naoTem}</p>
      )}
      {alerta}
      {pendente ? (
        <div className="ajuste-fim">
          <button type="button" className="primario" disabled={ocupado || mudando !== null} onClick={aoMontar}>
            {t.montar}
          </button>
          <p className="ver-suave" role="status">
            {t.mudou}
          </p>
        </div>
      ) : null}
      {semImagem.length ? (
        <div className="fotos-sem">
          <h3>{t.semFoto(semImagem.length)}</h3>
          <ul>
            {semImagem.map((m) => (
              <li key={m.chave}>
                <strong>{m.nome}</strong> ({relogio(m.inicio_tela ?? m.inicio)}): {porQueSem(m)}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </>
  );
}
