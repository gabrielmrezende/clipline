import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  Bloco,
  Momento,
  OrcamentoIa,
  Pedido,
  ResumoFotos,
  baixarFotosDoEpisodio,
  gerarImagensIaDoEpisodio,
  lerMomentos,
  listarTarefas,
  orcamentoDeIaDoEpisodio,
  resumoDeFotosDoEpisodio,
} from "../api";
import { useConfirmar } from "./Confirmacao";
import {
  Alerta,
  AndamentoPedido,
  AvisosDoResumo,
  ativo,
  confirmacaoDeFotos,
  confirmacaoDeIa,
  ehDeImagens,
  mensagem,
  paraRetomar,
  rotuloDeFotos,
  rotuloDeIa,
  useAcompanhamento,
  useUmaPorVez,
} from "./imagensComum";
import { doServidor } from "../servidor";
import { textos } from "../textos";

interface Props {
  ep: string;
  cortes: Bloco[];
}

type Leitura = { momentos: Momento[] } | { erro: string };

function Numeros({ momentos }: { momentos: Momento[] }) {
  const t = textos().imagens;
  const ativos = momentos.filter((m) => !m.descartar);
  if (ativos.length === 0) return <span className="suave">{t.semMomentos}</span>;
  const fotos = ativos.filter((m) => m.tipo === "foto").reduce((soma, m) => soma + m.fotos_prontas.length, 0);
  const prompts = ativos.filter((m) => m.tipo === "ia" && m.aprovado).length;
  const imagens = ativos.reduce((soma, m) => soma + m.ia.length, 0);
  return (
    <span>
      {[t.momentos(ativos.length), t.baixadas(fotos), t.aprovados(prompts), t.geradas(imagens)].join(", ")}
    </span>
  );
}

export function ImagensDoEpisodio({ ep, cortes }: Props) {
  const t = textos().imagens;
  const [leituras, setLeituras] = useState<Record<number, Leitura>>({});
  const [resumo, setResumo] = useState<ResumoFotos | null>(null);
  const [orcamento, setOrcamento] = useState<OrcamentoIa | null>(null);
  const [pedido, setPedido] = useState<Pedido | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [erroPedido, setErroPedido] = useState<string | null>(null);
  const [erroResumo, setErroResumo] = useState<string | null>(null);
  const [erroOrcamento, setErroOrcamento] = useState<string | null>(null);
  const [avisoGlossario, setAvisoGlossario] = useState<string | null>(null);
  const [preparando, umaPorVez] = useUmaPorVez();
  const confirmar = useConfirmar();
  const vivo = useRef(true);
  const numeros = cortes.map((c) => c.numero).join(",");

  const lerCortes = useCallback(async () => {
    const lista = numeros ? numeros.split(",").map(Number) : [];
    let aviso: string | null = null;
    const lidos = await Promise.all(
      lista.map(async (n): Promise<[number, Leitura]> => {
        try {
          const d = await lerMomentos(ep, n);
          aviso = aviso ?? (d.aviso_glossario ? doServidor(d.aviso_glossario) : null);
          return [n, { momentos: d.momentos }];
        } catch (x) {
          return [n, { erro: mensagem(x) }];
        }
      }),
    );
    if (vivo.current) {
      setLeituras(Object.fromEntries(lidos));
      setAvisoGlossario(aviso);
    }
  }, [ep, numeros]);

  const lerResumo = useCallback(async () => {
    try {
      const r = await resumoDeFotosDoEpisodio(ep);
      if (vivo.current) {
        setResumo(r);
        setErroResumo(null);
      }
      return r;
    } catch (x) {
      if (vivo.current) setErroResumo(mensagem(x));
      return null;
    }
  }, [ep]);

  const lerOrcamento = useCallback(async () => {
    try {
      const o = await orcamentoDeIaDoEpisodio(ep);
      if (vivo.current) {
        setOrcamento(o);
        setErroOrcamento(null);
      }
      return o;
    } catch (x) {
      if (vivo.current) setErroOrcamento(mensagem(x));
      return null;
    }
  }, [ep]);

  useEffect(() => {
    vivo.current = true;
    void lerCortes();
    void lerResumo();
    void lerOrcamento();
    listarTarefas()
      .then((ts) => {
        const retomar = paraRetomar(ts.filter((t) => ehDeImagens(t) && t.episodio === ep));
        if (vivo.current && retomar) setPedido(retomar);
      })
      .catch(() => {
        /* sem lista: a aba abre sem andamento */
      });
    return () => {
      vivo.current = false;
    };
  }, [ep, lerCortes, lerResumo, lerOrcamento]);

  useAcompanhamento(
    pedido,
    setPedido,
    () => {
      void lerCortes();
      void lerResumo();
      void lerOrcamento();
    },
    () => {
      setErroPedido(t.perdido);
      void lerCortes();
    },
  );

  async function enviarPedido(enviar: () => Promise<Pedido>) {
    setEnviando(true);
    setErroPedido(null);
    try {
      const novo = await enviar();
      if (vivo.current) setPedido(novo);
    } catch (x) {
      if (vivo.current) setErroPedido(mensagem(x));
    } finally {
      if (vivo.current) setEnviando(false);
    }
  }

  // O botão fica desabilitado enquanto lê o resumo ou o orçamento: um clique duplo confirma uma vez só.
  function baixar() {
    return umaPorVez(async () => {
      setErroPedido(null);
      const r = await lerResumo();
      if (!r) return;
      if (await confirmar(confirmacaoDeFotos(r, t.substituidas))) await enviarPedido(() => baixarFotosDoEpisodio(ep));
    });
  }

  function gerar() {
    return umaPorVez(async () => {
      setErroPedido(null);
      const o = await lerOrcamento();
      if (!o || o.imagens === 0) return;
      // Só o que estava no orçamento confirmado: o que for aprovado depois fica para o próximo clique.
      if (await confirmar(confirmacaoDeIa(o))) await enviarPedido(() => gerarImagensIaDoEpisodio(ep, o.itens));
    });
  }

  const ocupado = ativo(pedido) || enviando || preparando;

  /** Refaz um pedido interrompido pelo mesmo caminho do botão (e a mesma confirmação); montar é por corte. */
  const refazer: Record<string, (() => void) | undefined> = {
    fotos: () => (resumo?.fotos === 0 ? setErroPedido(t.nadaPendente) : void baixar()),
    ia: () => (orcamento?.imagens === 0 ? setErroPedido(t.nadaPendente) : void gerar()),
  };

  return (
    <section aria-label={t.titulo} className="bloco-imagens">
      <Alerta texto={avisoGlossario} />
      <div className="acoes-musica">
        <button type="button" disabled={ocupado || !resumo || resumo.fotos === 0} onClick={() => void baixar()}>
          {rotuloDeFotos(resumo)}
        </button>
        <button type="button" disabled={ocupado || !orcamento || orcamento.imagens === 0} onClick={() => void gerar()}>
          {rotuloDeIa(orcamento)}
        </button>
      </div>
      <AvisosDoResumo resumo={resumo} />
      <Alerta texto={erroResumo === avisoGlossario ? null : erroResumo} />
      <Alerta texto={erroOrcamento === avisoGlossario ? null : erroOrcamento} />
      <Alerta texto={erroPedido} />
      {pedido ? (
        <AndamentoPedido pedido={pedido} aoMudar={setPedido} aoTentarDeNovo={refazer[pedido.tipo ?? ""]} />
      ) : null}
      {cortes.length === 0 ? <p>{textos().episodio.nenhum}</p> : null}
      <ul className="resumo-cortes">
        {cortes.map((c) => {
          const leitura = leituras[c.numero];
          return (
            <li key={c.numero}>
              <Link to={`/episodios/${encodeURIComponent(ep)}/cortes/${c.numero}`} className="alvo-inline">
                {c.numero}. {c.titulo}
              </Link>
              <p>
                {!leitura ? (
                  <span className="suave">{textos().tela.carregando}</span>
                ) : "erro" in leitura ? (
                  <span role="alert" className="mensagem-erro">
                    {leitura.erro}
                  </span>
                ) : (
                  <Numeros momentos={leitura.momentos} />
                )}
              </p>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
