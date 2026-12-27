import "./programar.css";
import { Fragment, useCallback, useEffect, useId, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  CorteAProgramar,
  CorteProgramado,
  ErroApi,
  EscolhaDoLote,
  ItemPublicacao,
  Medidas,
  Pedido,
  Programacao,
  ResumoDoLote,
  Ritmo,
  cancelarPublicacao,
  cancelarTarefa,
  confirmarLote,
  lerProgramacao,
  listarTarefas,
  resumoDoLote,
  urlDaCapa,
} from "../api";
import { EsqueletoLinhas } from "../componentes/Esqueleto";
import { enderecoDoCorte } from "../componentes/Capa";
import { moldura } from "../componentes/formato";
import { frase } from "../frase";
import { NOMES, explicar, explicarTodos, motivoDeData, redeDoMotivo } from "../motivos";
import { diaCurto, diaDaSemana, quando } from "../quando";
import { doServidor } from "../servidor";
import { lerIdioma, textos } from "../textos";
import { useAcompanharPedido } from "../useTarefas";

const ESPERA_DO_RITMO_MS = 250; // quem digita a hora não dispara uma conta por tecla
const ANDA = ["na fila", "montando"];

/** O que a pessoa mudou numa linha. */
interface Edicao {
  data: string;
  redes: string[];
  /** A data foi escolhida à mão: tirar ou pôr outro corte não mexe nela. */
  mexida: boolean;
  /** O que o servidor recusou no último resumo; some quando a linha muda. */
  recusa: string[];
}

export function Programar() {
  const { ep = "" } = useParams();
  return <ProgramarEpisodio key={ep} ep={ep} />;
}

/** O que impede este corte de ir, com as redes e a data que estão marcadas agora. */
export function motivosDaLinha(corte: CorteAProgramar, edicao: Edicao): string[] {
  if (edicao.recusa.length) return edicao.recusa;
  if (!corte.livres.length) return corte.sem_conta.map((r) => `${r}: conta não conectada`); // o resto já está na fila
  const valem = corte.problemas.filter((p) => {
    const rede = redeDoMotivo(p);
    return rede ? edicao.redes.includes(rede) : !(edicao.mexida && motivoDeData(p)); // a data nova, o resumo confere
  });
  const doCorte = valem.filter((p) => !redeDoMotivo(p));
  if (doCorte.length) return doCorte; // sem o vídeo ou o texto, o resto não importa ainda
  if (!edicao.redes.length) return ["nenhuma rede escolhida"];
  if (!edicao.data) return ["data inválida"];
  return valem;
}

/** Nenhuma escolha desta tela resolve: falta algo no próprio corte. */
const soNoCorte = (corte: CorteAProgramar) =>
  corte.livres.every((r) => corte.problemas.some((p) => (redeDoMotivo(p) ?? r) === r && !motivoDeData(p)));

function ProgramarEpisodio({ ep }: { ep: string }) {
  const t = textos().programar;
  const [dados, setDados] = useState<Programacao | null>(null);
  const [ritmo, setRitmo] = useState<Ritmo | null>(null);
  const [doCalendario, setDoCalendario] = useState(0);
  const [edicoes, setEdicoes] = useState<Record<number, Edicao>>({});
  const [fora, setFora] = useState<number[]>([]);
  const [resumo, setResumo] = useState<ResumoDoLote | null>(null);
  const [pedido, setPedido] = useState<Pedido | null>(null);
  const [final, setFinal] = useState<{ pedido: Pedido; certos: number } | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const vez = useRef(0);
  const espera = useRef<ReturnType<typeof setTimeout>>();
  const titulo = useRef<HTMLHeadingElement>(null);

  /** Lê a proposta. `manter`: o que fica do que a pessoa já mudou nas linhas. */
  const ler = useCallback(
    async (com: Ritmo | null, semEstes: number[], manter: "nada" | "redes" | "mexidas") => {
      const minha = ++vez.current;
      let lido = null as Programacao | null;
      try {
        const novo = await lerProgramacao(ep, com ?? undefined, semEstes);
        if (minha !== vez.current) return null;
        setErro(null);
        setDados(novo);
        lido = novo;
        setRitmo((atual) => atual ?? { inicio: novo.inicio, hora: novo.hora, intervalo: novo.intervalo, calendario: true });
        if (com?.calendario !== false) setDoCalendario(novo.itens.filter((i) => i.do_calendario).length);
        setEdicoes((antes) =>
          Object.fromEntries(
            novo.itens.map((i) => {
              const era = manter === "nada" ? undefined : antes[i.numero];
              const mexida = manter === "mexidas" && Boolean(era?.mexida);
              return [i.numero, { data: mexida ? era!.data : i.data, redes: era?.redes ?? i.redes, mexida, recusa: [] }];
            }),
          ),
        );
      } catch (x) {
        if (minha === vez.current) setErro(frase(x));
      }
      return lido;
    },
    [ep],
  );

  useEffect(() => {
    void ler(null, [], "nada");
    // Um lote que já estava andando (outra aba, ou a página recarregada) continua sendo mostrado.
    listarTarefas()
      .then((lista) => {
        const andando = lista.find((p) => p.episodio === ep && p.tipo === "programar" && ANDA.includes(p.estado));
        if (andando) setPedido(andando);
      })
      .catch(() => {
        /* sem a lista, a tela só não mostra o andamento */
      });
    return () => {
      vez.current += 1;
      clearTimeout(espera.current);
    };
  }, [ler, ep]);

  const terminar = useCallback(
    async (fim: Pedido | null) => {
      setFora([]);
      const agora = await ler(null, [], "nada");
      setPedido(null);
      setFinal(fim && { pedido: fim, certos: quantosForam(fim, agora) });
    },
    [ler],
  );
  useAcompanharPedido(pedido, setPedido, (fim) => void terminar(fim), () => void terminar(null));

  // Cada passo troca a tela inteira: o título novo recebe o foco, e a leitura começa do alto.
  const passo = pedido ? "andando" : final ? "feito" : resumo ? "resumo" : "editar";
  const passoAntes = useRef(passo);
  useEffect(() => {
    if (passoAntes.current === passo) return;
    passoAntes.current = passo;
    titulo.current?.focus({ preventScroll: true });
    window.scrollTo?.(0, 0);
  }, [passo]);

  function mudarRitmo(mudanca: Partial<Ritmo>) {
    if (!ritmo) return;
    const novo = { ...ritmo, ...mudanca };
    setRitmo(novo);
    clearTimeout(espera.current);
    if (novo.inicio && novo.hora) espera.current = setTimeout(() => void ler(novo, fora, "redes"), ESPERA_DO_RITMO_MS);
  }

  const mudarLinha = (n: number, mudanca: Partial<Edicao>) =>
    setEdicoes((antes) => ({ ...antes, [n]: { ...antes[n], recusa: [], ...mudanca } }));

  function alternarFora(n: number) {
    const novos = fora.includes(n) ? fora.filter((x) => x !== n) : [...fora, n];
    setFora(novos);
    void ler(ritmo, novos, "mexidas");
  }

  async function verResumo(itens: EscolhaDoLote[]) {
    setOcupado(true);
    setErro(null);
    try {
      setResumo(await resumoDoLote(ep, itens));
    } catch (x) {
      const recusados = x instanceof ErroApi && Array.isArray(x.corpo?.recusados) ? (x.corpo.recusados as { numero: number; problemas: string[] }[]) : [];
      if (recusados.length) {
        setEdicoes((antes) => {
          const depois = { ...antes };
          for (const r of recusados) if (depois[r.numero]) depois[r.numero] = { ...depois[r.numero], recusa: r.problemas };
          return depois;
        });
        setErro(t.recusados);
      } else setErro(frase(x));
    } finally {
      setOcupado(false);
    }
  }

  async function confirmar() {
    if (!resumo) return;
    setOcupado(true);
    setErro(null);
    try {
      const itens = resumo.itens.map(({ numero, data, redes }) => ({ numero, data, redes }));
      setPedido(await confirmarLote(ep, itens, resumo.marca));
      setResumo(null);
    } catch (x) {
      if (x instanceof ErroApi && x.status === 409) {
        setResumo(null);
        await ler(ritmo, fora, "mexidas");
        setErro(t.mudou);
      } else setErro(frase(x));
    } finally {
      setOcupado(false);
    }
  }

  const cabeca = (texto: string) => (
    <>
      <Link to={`/episodios/${encodeURIComponent(ep)}`} className="alvo-inline">
        {ep}
      </Link>
      <h1 ref={titulo} tabIndex={-1}>
        {texto}
      </h1>
    </>
  );
  const alerta = erro ? (
    <p role="alert" className="mensagem-erro">
      {erro}
    </p>
  ) : null;

  if (!dados || !ritmo) {
    return (
      <main className="coluna programar" aria-busy={!erro}>
        {cabeca(t.titulo)}
        {alerta ?? <EsqueletoLinhas rotulo={t.carregando} linhas={6} />}
      </main>
    );
  }
  const programados = (jaDito = false) => (
    <Programados ep={ep} cortes={dados.programados} jaDito={jaDito} aoCancelar={async () => void (await ler(ritmo, fora, "mexidas"))} />
  );

  if (pedido) {
    return (
      <main className="coluna programar">
        {cabeca(t.andando)}
        <Andando pedido={pedido} dados={dados} />
      </main>
    );
  }
  if (final) {
    const { pedido: fim, certos } = final;
    const total = fim.cortes?.length ?? 0;
    const falhas = falhasDoLote(fim);
    return (
      <main className="coluna programar">
        {cabeca(t.feito(certos, total))}
        {fim.estado === "cancelado" ? <p>{t.parou}</p> : null}
        {fim.estado !== "cancelado" && !falhas.length && certos < total ? (
          <p role="alert" className="mensagem-erro">
            {doServidor(fim.mensagem)}
          </p>
        ) : null}
        {falhas.length ? (
          <section className="prog-falhas" aria-label={t.naoForam}>
            <ul>
              {falhas.map((f) => (
                <li key={f.numero}>
                  <strong>
                    {f.numero}. {tituloDe(dados, f.numero)}
                  </strong>{" "}
                  {f.motivo}
                </li>
              ))}
            </ul>
          </section>
        ) : null}
        {alerta}
        {programados(true)}
        <div className="prog-fim">
          {dados.itens.length ? (
            <button type="button" onClick={() => setFinal(null)}>
              {t.faltam}
            </button>
          ) : null}
          <Link to="/" className="alvo-inline">
            {t.inicio}
          </Link>
        </div>
      </main>
    );
  }
  if (resumo) {
    return (
      <main className="coluna programar">
        {cabeca(t.lerTitulo)}
        <Resumo ep={ep} resumo={resumo} dados={dados} ocupado={ocupado} alerta={alerta} aoVoltar={() => (setErro(null), setResumo(null))} aoConfirmar={() => void confirmar()} />
      </main>
    );
  }
  if (!dados.itens.length) {
    return (
      <main className="coluna programar">
        {cabeca(t.titulo)}
        {alerta}
        <p>{t.vazio}</p>
        {programados()}
        <div className="prog-fim">
          <Link to="/" className="alvo-inline">
            {t.inicio}
          </Link>
        </div>
      </main>
    );
  }
  if (!dados.contas.length) {
    return (
      <main className="coluna programar">
        {cabeca(t.titulo)}
        {alerta}
        <p className="prog-sub">
          {t.semConta} {t.semContaTexto}
        </p>
        <ul className="prog-lista">
          {dados.itens.map((c) => (
            <li key={c.numero} className="prog-linha prog-simples">
              <Capinha ep={ep} corte={c} />
              <h2>
                {c.numero}. {c.titulo}
              </h2>
              <Link to={enderecoDoCorte(ep, c.numero)} className="prog-abrir" aria-label={`${t.abrir}: ${c.titulo}`}>
                {t.abrir}
              </Link>
            </li>
          ))}
        </ul>
        {programados()}
      </main>
    );
  }

  const vao = dados.itens
    .filter((c) => !fora.includes(c.numero) && edicoes[c.numero] && motivosDaLinha(c, edicoes[c.numero]).length === 0)
    .map((c) => ({ numero: c.numero, data: edicoes[c.numero].data, redes: edicoes[c.numero].redes }));
  const datas = vao.map((v) => v.data).sort();
  const semConta = [...new Set(dados.itens.flatMap((c) => c.sem_conta))].map((r) => NOMES[r]);
  return (
    <main className="coluna programar">
      {cabeca(t.titulo)}
      <p className="prog-sub">{t.sub}</p>
      <Controles ritmo={ritmo} dados={dados} doCalendario={doCalendario} aoMudar={mudarRitmo} />
      {semConta.length ? <p className="prog-nota">{t.semContaDe(semConta.join(", "))}</p> : null}
      <ul className="prog-lista">
        {dados.itens.map((c) => (
          <Linha
            key={c.numero}
            ep={ep}
            corte={c}
            edicao={edicoes[c.numero]}
            hoje={dados.hoje}
            fora={fora.includes(c.numero)}
            aoMudar={(m) => mudarLinha(c.numero, m)}
            aoTirar={() => alternarFora(c.numero)}
          />
        ))}
      </ul>
      {alerta}
      <div className="prog-barra">
        <p role="status">{vao.length ? t.vao(vao.length, diaCurto(datas[0]), diaCurto(datas[datas.length - 1])) : t.nenhum}</p>
        <button type="button" className="primario" disabled={ocupado || !vao.length} onClick={() => void verResumo(vao)}>
          {ocupado ? t.conferindo : t.resumo}
        </button>
      </div>
      {programados()}
    </main>
  );
}

// A lista de fusos está em inglês ("America/New_York"); o servidor manda a cidade em português.
// Brasília tem o mesmo nome nas duas línguas, e não é a cidade que dá nome ao fuso dela.
const cidadeDe = (dados: Programacao) =>
  lerIdioma() === "pt" || dados.fuso_id === "America/Sao_Paulo" ? dados.fuso : dados.fuso_id.split("/").pop()!.replace(/_/g, " ");

function Controles({ ritmo, dados, doCalendario, aoMudar }: { ritmo: Ritmo; dados: Programacao; doCalendario: number; aoMudar: (m: Partial<Ritmo>) => void }) {
  const t = textos().programar;
  const id = useId();
  return (
    <div className="prog-controles">
      <div>
        <label htmlFor={`${id}-inicio`}>{t.comecar}</label>
        <input id={`${id}-inicio`} type="date" min={dados.hoje} value={ritmo.inicio} onChange={(e) => aoMudar({ inicio: e.target.value })} />
      </div>
      <div>
        <label htmlFor={`${id}-hora`}>{t.hora}</label>
        <input id={`${id}-hora`} type="time" value={ritmo.hora} aria-describedby={`${id}-fuso`} onChange={(e) => aoMudar({ hora: e.target.value })} />
      </div>
      <div>
        <label htmlFor={`${id}-espaco`}>{t.espaco}</label>
        <select id={`${id}-espaco`} value={ritmo.intervalo} onChange={(e) => aoMudar({ intervalo: Number(e.target.value) })}>
          {Object.entries(t.espacos).map(([dias, nome]) => (
            <option key={dias} value={dias}>
              {nome}
            </option>
          ))}
        </select>
      </div>
      <p id={`${id}-fuso`} className="prog-fuso">
        {t.fuso(cidadeDe(dados))}
      </p>
      {doCalendario ? (
        <label className="prog-calendario">
          <input type="checkbox" checked={ritmo.calendario} onChange={(e) => aoMudar({ calendario: e.target.checked })} />
          {t.calendario(doCalendario)}
        </label>
      ) : null}
    </div>
  );
}

/** A capa pequena que identifica o corte. */
function Capinha({ ep, corte }: { ep: string; corte: Medidas & { numero: number; video: string | null } }) {
  const [falhou, setFalhou] = useState(false);
  return (
    <span className="prog-capa" aria-hidden="true" {...moldura(corte)}>
      {corte.video && !falhou ? (
        <img
          src={urlDaCapa(ep, corte.numero, corte.video)}
          alt=""
          loading="lazy"
          onError={() => setFalhou(true)}
        />
      ) : (
        corte.numero
      )}
    </span>
  );
}

interface PropsDaLinha {
  ep: string;
  corte: CorteAProgramar;
  edicao: Edicao;
  hoje: string;
  fora: boolean;
  aoMudar: (m: Partial<Edicao>) => void;
  aoTirar: () => void;
}

function Linha({ ep, corte, edicao, hoje, fora, aoMudar, aoTirar }: PropsDaLinha) {
  const t = textos().programar;
  const id = useId();
  const motivos = motivosDaLinha(corte, edicao);
  const parada = soNoCorte(corte);
  const edita = !fora && !parada;
  return (
    <li className="prog-linha" data-quieta={!edita || undefined}>
      <Capinha ep={ep} corte={corte} />
      <div className="prog-nome">
        <h2>
          {corte.numero}. {corte.titulo}
        </h2>
        {motivos.length && (parada || !fora) ? (
          <div className="prog-motivo" id={`${id}-motivo`}>
            {explicarTodos(motivos, edicao.redes).map((m) => (
              <p key={m}>{m}</p>
            ))}
          </div>
        ) : null}
        {edita && !motivos.length
          ? corte.falhas.map((f) => (
              <p key={f.rede} className="prog-motivo">
                {t.falhou(NOMES[f.rede] ?? f.rede, f.erro.replace(/^(?:\w+: )?/, ""))}
              </p>
            ))
          : null}
        {parada ? (
          <Link to={enderecoDoCorte(ep, corte.numero)} className="prog-abrir" aria-label={`${t.abrir}: ${corte.titulo}`}>
            {t.abrir}
          </Link>
        ) : (
          <p className="prog-dia">
            {edita ? diaDaSemana(edicao.data) : null}
            <button type="button" className="discreto" aria-label={`${fora ? t.por : t.tirar}: ${corte.titulo}`} onClick={aoTirar}>
              {fora ? t.por : t.tirar}
            </button>
          </p>
        )}
      </div>
      {edita ? (
        <>
          <input
            type="datetime-local"
            aria-label={t.diaDe(corte.titulo)}
            aria-describedby={motivos.length ? `${id}-motivo` : undefined}
            min={`${hoje}T00:00`}
            value={edicao.data}
            onChange={(e) => aoMudar({ data: e.target.value, mexida: true })}
          />
          <fieldset className="prog-redes">
            <legend className="so-leitor">{t.redesDe(corte.titulo)}</legend>
            {corte.livres.map((r) => (
              <label key={r}>
                <input
                  type="checkbox"
                  checked={edicao.redes.includes(r)}
                  onChange={(e) =>
                    aoMudar({ redes: corte.livres.filter((x) => (x === r ? e.target.checked : edicao.redes.includes(x))) })
                  }
                />
                {NOMES[r]}
              </label>
            ))}
          </fieldset>
        </>
      ) : null}
    </li>
  );
}

const linhaALinha = (texto: string) => texto.split("\n").map(doServidor).join("\n");

/** O texto do servidor em pedaços: as linhas do alto e o corpo de cada rede. O que vai para a rede fica como está. */
export function partesDoResumo(texto: string): { alto: string; redes: { titulo: string; corpo: string }[] } {
  const [primeiro, ...resto] = texto.split(/\n\n(?=== (?:YouTube|Instagram|TikTok)(?: \(.*\))?\n)/);
  return {
    alto: linhaALinha(primeiro.split("\n").slice(1).join("\n")), // a primeira linha é o título, que já está no alto do corte
    redes: resto.map((parte) => {
      const fim = parte.indexOf("\n");
      const [titulo, corpo] = [parte.slice(3, fim), parte.slice(fim + 1)];
      return { titulo: doServidor(titulo), corpo: titulo.startsWith("YouTube") ? comCampos(corpo) : corpo };
    }),
  };
}

/** No YouTube, os campos (título, tags, playlist) vêm antes da linha em branco; depois dela é a descrição. */
function comCampos(corpo: string): string {
  const fim = corpo.indexOf("\n\n");
  return fim < 0 ? corpo : linhaALinha(corpo.slice(0, fim)) + corpo.slice(fim);
}

interface PropsDoResumo {
  ep: string;
  resumo: ResumoDoLote;
  dados: Programacao;
  ocupado: boolean;
  alerta: React.ReactNode;
  aoVoltar: () => void;
  aoConfirmar: () => void;
}

function Resumo({ ep, resumo, dados, ocupado, alerta, aoVoltar, aoConfirmar }: PropsDoResumo) {
  const t = textos().programar;
  const [aberto, setAberto] = useState(false);
  const lista = useRef<HTMLUListElement>(null);
  const usadas = new Set(resumo.itens.flatMap((i) => i.redes));
  const naHora = ["instagram", "tiktok"].filter((r) => usadas.has(r)).map((r) => NOMES[r]);
  const cortes = new Map(dados.itens.map((i) => [i.numero, i]));

  function abrirTudo() {
    lista.current?.querySelectorAll("details").forEach((d) => (d.open = !aberto));
    setAberto(!aberto);
  }

  return (
    <>
      <ul className="prog-avisos">
        {usadas.has("youtube") ? <li>{t.youtube[resumo.modos.youtube]}</li> : null}
        {naHora.length ? <li>{t.naHora(naHora)}</li> : null}
        {usadas.has("tiktok") && resumo.modos.tiktok === "rascunho" ? <li>{t.rascunho}</li> : null}
      </ul>
      <button type="button" className="discreto prog-abrir-tudo" aria-expanded={aberto} onClick={abrirTudo}>
        {aberto ? t.fecharTextos : t.abrirTextos}
      </button>
      <ul className="prog-lista" ref={lista}>
        {resumo.itens.map((i) => {
          const { alto, redes } = partesDoResumo(i.resumo);
          return (
            <li key={i.numero} className="prog-linha prog-lido">
              <Capinha ep={ep} corte={cortes.get(i.numero) ?? { numero: i.numero, video: null }} />
              <div className="prog-nome">
                <h2>
                  {i.numero}. {i.titulo}
                </h2>
                <p className="prog-alto">{alto.replace(`(${dados.fuso}`, `(${cidadeDe(dados)}`)}</p>
                <details>
                  <summary>{t.textosDe(i.redes.map((r) => NOMES[r]).join(", "))}</summary>
                  {redes.map((r) => (
                    <div key={r.titulo}>
                      <h3>{r.titulo}</h3>
                      <p className="prog-corpo">{r.corpo}</p>
                    </div>
                  ))}
                </details>
              </div>
            </li>
          );
        })}
      </ul>
      {alerta}
      <div className="prog-barra">
        <button type="button" className="discreto" disabled={ocupado} onClick={aoVoltar}>
          {t.voltar}
        </button>
        <button type="button" className="primario" disabled={ocupado} onClick={aoConfirmar}>
          {t.confirmar(resumo.itens.length)}
        </button>
      </div>
    </>
  );
}

const tituloDe = (dados: Programacao, n: number) => [...dados.itens, ...dados.programados].find((c) => c.numero === n)?.titulo ?? "";

/** De "Corte 2: youtube: HTTP 403; tiktok: ..." saem o número e os motivos em palavras simples. */
export function falhasDoLote(pedido: Pedido): { numero: number; motivo: string }[] {
  return (pedido.avisos ?? []).flatMap((aviso) => {
    const achado = /^Corte (\d+): ([\s\S]+)$/.exec(aviso);
    return achado ? [{ numero: Number(achado[1]), motivo: achado[2].split(/; (?=(?:youtube|instagram|tiktok): )/).map(explicar).join(" ") }] : [];
  });
}

/** Contado uma vez, quando o lote termina: cancelar um corte depois não muda o que aconteceu. */
function quantosForam(pedido: Pedido, agora: Programacao | null): number {
  const falharam = new Set(falhasDoLote(pedido).map((f) => f.numero));
  const semFalha = (pedido.cortes ?? []).filter((n) => !falharam.has(n));
  if (!agora) return pedido.estado === "pronto" ? semFalha.length : 0;
  return semFalha.filter((n) => agora.programados.some((p) => p.numero === n)).length;
}

function Andando({ pedido, dados }: { pedido: Pedido; dados: Programacao }) {
  const t = textos().programar;
  const [parando, setParando] = useState(false);
  const cortes = pedido.cortes ?? [];
  const agora = Number(/(\d+) de \d+/.exec(pedido.progresso ?? "")?.[1] ?? 0);
  return (
    <>
      <div className="prog-trilho" aria-hidden="true">
        <span style={{ transform: `scaleX(${cortes.length ? Math.max(0, agora - 1) / cortes.length : 0})` }} />
      </div>
      <p role="status">
        {agora ? (
          <>
            {t.posicao(agora, cortes.length)}. {tituloDe(dados, cortes[agora - 1])}
          </>
        ) : (
          t.esperando
        )}
      </p>
      <p className="prog-sub">{t.fechar}</p>
      <button
        type="button"
        disabled={parando || pedido.cancelando || agora === cortes.length}
        onClick={() => {
          setParando(true);
          cancelarTarefa(pedido.id).catch(() => setParando(false)); // terminou antes do clique: a tela já vai mudar
        }}
      >
        {parando || pedido.cancelando ? t.parando : t.parar}
      </button>
    </>
  );
}

/** As redes no mesmo pé ficam na mesma linha: "Instagram, TikTok: espera o horário". */
function porEstado(itens: ItemPublicacao[]): [string, ItemPublicacao[]][] {
  const t = textos().programar;
  const juntos = new Map<string, ItemPublicacao[]>();
  for (const i of itens) {
    const estado = i.estado === "agendado" && i.erro ? t.deNovo : t.itens[i.estado] ?? i.estado;
    juntos.set(estado, [...(juntos.get(estado) ?? []), i]);
  }
  return [...juntos];
}

interface PropsDosProgramados {
  ep: string;
  cortes: CorteProgramado[];
  /** O título da tela já diz que estão programados. */
  jaDito: boolean;
  aoCancelar: () => Promise<void>;
}

function Programados({ ep, cortes, jaDito, aoCancelar }: PropsDosProgramados) {
  const t = textos().programar;
  const id = useId();
  const [ocupado, setOcupado] = useState(false);
  const [recado, setRecado] = useState("");
  const aviso = useRef<HTMLParagraphElement>(null);
  const [erro, setErro] = useState<string | null>(null);

  async function cancelar(corte: CorteProgramado) {
    setOcupado(true);
    setErro(null);
    setRecado("");
    const redes = corte.itens.filter((i) => i.estado === "agendado").map((i) => i.rede);
    try {
      await cancelarPublicacao(ep, corte.numero, redes);
      await aoCancelar();
      setRecado(t.cancelado(corte.titulo, redes.map((r) => NOMES[r]).join(", "), redes.length < corte.itens.length));
      aviso.current?.focus({ preventScroll: true }); // o botão clicado saiu da tela
    } catch (x) {
      setErro(frase(x));
    } finally {
      setOcupado(false);
    }
  }

  return (
    <section className="prog-ja" aria-labelledby={`${id}-ja`} hidden={!cortes.length && !recado}>
      <h2 id={`${id}-ja`} className={jaDito ? "so-leitor" : undefined}>
        {t.ja}
      </h2>
      <p role="status" className="prog-nota" ref={aviso} tabIndex={-1}>
        {recado}
      </p>
      {erro ? (
        <p role="alert" className="mensagem-erro">
          {erro}
        </p>
      ) : null}
      <ul className="prog-lista">
        {cortes.map((c) => (
          <li key={c.numero} className="prog-linha prog-simples">
            <Capinha ep={ep} corte={c} />
            <div className="prog-nome">
              <h3>
                {c.numero}. {c.titulo}
              </h3>
              <p className="prog-dia">{quando(c.itens[0].data)}</p>
              <ul className="prog-estados">
                {porEstado(c.itens).map(([estado, itens]) => (
                  <li key={estado} data-ruim={["erro", "conferir"].includes(itens[0].estado) || undefined}>
                    {itens.map((i, posicao) => (
                      <Fragment key={i.rede}>
                        {posicao ? ", " : null}
                        {i.link ? (
                          <a href={i.link} target="_blank" rel="noreferrer">
                            {NOMES[i.rede]}
                          </a>
                        ) : (
                          NOMES[i.rede]
                        )}
                      </Fragment>
                    ))}
                    : {estado}
                  </li>
                ))}
              </ul>
            </div>
            {c.itens.some((i) => i.estado === "agendado") ? (
              <button type="button" className="discreto" disabled={ocupado} aria-label={t.cancelarDe(c.titulo)} onClick={() => void cancelar(c)}>
                {t.cancelar}
              </button>
            ) : null}
          </li>
        ))}
      </ul>
    </section>
  );
}
