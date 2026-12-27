import { ChangeEvent, useCallback, useEffect, useRef, useState } from "react";
import { CamposPost, ErroApi, Post, caminhoCorte, enviarJson, pedir } from "../api";
import { copiarTexto } from "../copiar";
import { explicar } from "../motivos";
import { doServidor } from "../servidor";
import { lerIdioma, textos } from "../textos";
import { useConfirmar } from "./Confirmacao";
import { EsqueletoLinhas } from "./Esqueleto";

interface Props {
  ep: string;
  n: number | string;
  /** Muda quando algo de fora (a troca de música) alterou o post.md. */
  recarregarSinal: number;
}

const CAMPOS: { chave: keyof CamposPost; limite: number; linhas: number }[] = [
  { chave: "youtube_titulo", limite: 100, linhas: 2 },
  { chave: "youtube_descricao", limite: 5000, linhas: 8 },
  { chave: "instagram", limite: 2200, linhas: 8 },
  { chave: "tiktok", limite: 2200, linhas: 6 },
];

const VAZIO: CamposPost = { youtube_titulo: "", youtube_descricao: "", instagram: "", tiktok: "" };
const ESPERA_MS = 400;

function mensagem(x: unknown): string {
  return x instanceof ErroApi ? doServidor(x.detail) : textos().imagens.inesperado;
}

const avisoDito = (aviso: string) => (lerIdioma() === "pt" ? aviso : explicar(aviso));

export function EditorPost({ ep, n, recarregarSinal }: Props) {
  const t = textos().editor;
  const caminho = `${caminhoCorte(ep, n)}/post`;
  const [carregando, setCarregando] = useState(true);
  const [post, setPost] = useState<Post | null>(null);
  const [campos, setCampos] = useState<CamposPost>(VAZIO);
  const [versao, setVersao] = useState<string | null>(null);
  const [erroLeitura, setErroLeitura] = useState<string | null>(null);
  const [avisos, setAvisos] = useState<string[]>([]);
  const [salvo, setSalvo] = useState(false);
  const [erroSalvar, setErroSalvar] = useState<string | null>(null);
  const [conflito, setConflito] = useState(false);
  const [disco, setDisco] = useState<Post | null>(null);
  const [erroDisco, setErroDisco] = useState<string | null>(null);
  const [salvando, setSalvando] = useState(false);
  const [copia, setCopia] = useState<string | null>(null);
  const confirmar = useConfirmar();
  const temporizador = useRef<ReturnType<typeof setTimeout> | null>(null);
  const sequencia = useRef(0);
  const camposRef = useRef<CamposPost>(VAZIO);
  const carregadosRef = useRef<CamposPost>(VAZIO);
  const sinalAnterior = useRef(recarregarSinal);
  const [creditoMudou, setCreditoMudou] = useState(false);
  camposRef.current = campos;

  const limparConflito = useCallback(() => {
    setConflito(false);
    setDisco(null);
    setErroDisco(null);
  }, []);

  /** Põe nos campos um post lido do disco e esquece conferências pendentes. */
  const aplicar = useCallback((dados: Post & { campos: CamposPost }) => {
    sequencia.current += 1;
    if (temporizador.current) clearTimeout(temporizador.current);
    setPost(dados);
    setErroLeitura(null);
    carregadosRef.current = dados.campos;
    setCreditoMudou(false);
    setCampos(dados.campos);
    setVersao(dados.versao);
    setAvisos(dados.avisos ?? []);
  }, []);

  const carregar = useCallback(async () => {
    sequencia.current += 1;
    if (temporizador.current) clearTimeout(temporizador.current);
    try {
      const dados = await pedir<Post>(caminho);
      if (dados.erro || !dados.campos) {
        setPost(null);
        setErroLeitura(dados.erro ?? t.ilegivel);
        setVersao(null);
      } else {
        aplicar({ ...dados, campos: dados.campos });
      }
    } catch (x) {
      setPost(null);
      setErroLeitura(mensagem(x));
    }
    setSalvo(false);
    setErroSalvar(null);
    limparConflito();
    setCarregando(false);
  }, [caminho, aplicar, limparConflito, t.ilegivel]);

  useEffect(() => {
    setCarregando(true);
    void carregar();
    return () => {
      if (temporizador.current) clearTimeout(temporizador.current);
    };
  }, [carregar]);

  useEffect(() => {
    if (sinalAnterior.current === recarregarSinal) return;
    sinalAnterior.current = recarregarSinal;
    const sujo = CAMPOS.some(({ chave }) => camposRef.current[chave] !== carregadosRef.current[chave]);
    if (sujo) setCreditoMudou(true);
    else void carregar();
  }, [recarregarSinal, carregar]);

  function agendarConferencia(novos: CamposPost) {
    if (temporizador.current) clearTimeout(temporizador.current);
    temporizador.current = setTimeout(() => {
      const minha = ++sequencia.current;
      enviarJson<{ avisos: string[] }>(`${caminho}/conferir`, "POST", { campos: novos })
        .then((r) => {
          if (minha === sequencia.current) setAvisos(r.avisos);
        })
        .catch(() => {
          /* a conferência é só uma ajuda; o salvar mostra o erro real */
        });
    }, ESPERA_MS);
  }

  function editar(chave: keyof CamposPost, e: ChangeEvent<HTMLTextAreaElement>) {
    const novos = { ...campos, [chave]: e.target.value };
    setCampos(novos);
    setSalvo(false);
    agendarConferencia(novos);
  }

  /** Depois de um 409: lê o post de novo só para mostrar o disco; o rascunho fica nos campos. */
  async function lerDisco() {
    setConflito(true);
    setDisco(null);
    setErroDisco(null);
    try {
      const dados = await pedir<Post>(caminho);
      if (dados.erro || !dados.campos || dados.versao === null) {
        setErroDisco(dados.erro ?? t.ilegivel);
      } else {
        setDisco(dados);
      }
    } catch (x) {
      setErroDisco(mensagem(x));
    }
  }

  async function salvar(versaoEnviada: string | null) {
    if (versaoEnviada === null) return;
    setSalvando(true);
    setSalvo(false);
    setErroSalvar(null);
    try {
      const r = await enviarJson<{ versao: string; avisos: string[] }>(caminho, "PUT", {
        versao: versaoEnviada,
        campos,
      });
      setVersao(r.versao);
      setAvisos(r.avisos);
      carregadosRef.current = campos;
      setCreditoMudou(false);
      setSalvo(true);
      limparConflito();
    } catch (x) {
      if (x instanceof ErroApi && x.status === 409) await lerDisco();
      else setErroSalvar(mensagem(x));
    } finally {
      setSalvando(false);
    }
  }

  async function usarArquivo() {
    const doDisco = disco;
    if (!doDisco?.campos) return;
    const sim = await confirmar({
      titulo: t.descartar,
      confirmar: t.descartarBotao,
      tom: "irreversivel",
    });
    if (!sim || !doDisco.campos) return;
    aplicar({ ...doDisco, campos: doDisco.campos });
    setSalvo(false);
    setErroSalvar(null);
    limparConflito();
  }

  async function copiarCredito() {
    try {
      await copiarTexto(post?.credito ?? "");
      setCopia(t.creditoCopiado);
    } catch {
      setCopia(t.naoCopiou);
    }
  }

  if (carregando) return <EsqueletoLinhas rotulo={t.carregando} linhas={4} className="esqueleto-post" />;

  const quebrado = erroLeitura !== null;
  const leitura = Object.entries(post?.somente_leitura ?? {});

  return (
    <section aria-labelledby="titulo-post" className="editor-post">
      <h2 id="titulo-post">{t.titulo}</h2>
      {quebrado ? (
        <p role="alert" className="mensagem-erro">
          {erroLeitura}
        </p>
      ) : null}
      {creditoMudou ? (
        <p role="status" className="aviso">
          {t.creditoMudou}
        </p>
      ) : null}
      {CAMPOS.map(({ chave, limite, linhas }) => {
        const tamanho = campos[chave].length;
        const acima = tamanho > limite;
        return (
          <div key={chave} className="campo">
            <label htmlFor={`campo-${chave}`}>{t.campos[chave]}</label>
            <textarea
              id={`campo-${chave}`}
              rows={linhas}
              value={campos[chave]}
              disabled={quebrado}
              aria-describedby={`contador-${chave}`}
              aria-invalid={acima}
              onChange={(e) => editar(chave, e)}
            />
            <span id={`contador-${chave}`} className={acima ? "contador acima" : "contador"}>
              {tamanho}/{limite}
            </span>
            {disco?.campos && disco.campos[chave] !== campos[chave] ? (
              <div className="no-arquivo">
                <span>{t.noArquivo}</span>
                <pre>{disco.campos[chave]}</pre>
              </div>
            ) : null}
          </div>
        );
      })}
      <div className="avisos-post" role="status">
        {avisos.length > 0 ? (
          <>
            <h3>{t.avisos}</h3>
            <ul>
              {avisos.map((a, i) => (
                <li key={i} className="aviso">
                  ⚠ {avisoDito(a)}
                </li>
              ))}
            </ul>
          </>
        ) : null}
      </div>
      {leitura.length > 0 ? (
        <div className="somente-leitura">
          <h3>{t.leitura}</h3>
          {leitura.map(([titulo, texto]) => (
            <details key={titulo}>
              <summary>{titulo}</summary>
              <pre>{texto}</pre>
            </details>
          ))}
        </div>
      ) : null}
      {post?.credito ? (
        <div className="credito">
          <h3>{t.credito}</h3>
          <pre>{post.credito}</pre>
          <button type="button" className="discreto" onClick={copiarCredito}>
            {t.copiarCredito}
          </button>
          <span role="status" className="suave">
            {copia}
          </span>
        </div>
      ) : null}
      <div className="acoes-post">
        <button type="button" className="primario" onClick={() => void salvar(versao)} disabled={quebrado || salvando}>
          {t.salvar}
        </button>
        <span role="status">{salvo ? t.salvo : ""}</span>
      </div>
      {conflito ? (
        <div role="alert" className="mensagem-erro conflito">
          <p>{t.mudou}</p>
          {erroDisco ? <p>{erroDisco}</p> : null}
          {disco ? (
            <div className="acoes-conflito">
              <button type="button" onClick={() => void usarArquivo()} disabled={salvando}>
                {t.usarArquivo}
              </button>
              <button type="button" onClick={() => void salvar(disco.versao)} disabled={salvando}>
                {t.porCima}
              </button>
            </div>
          ) : null}
        </div>
      ) : null}
      {erroSalvar ? (
        <p role="alert" className="mensagem-erro">
          {erroSalvar}
        </p>
      ) : null}
    </section>
  );
}
