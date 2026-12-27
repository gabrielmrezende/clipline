import { useEffect, useState } from "react";
import "./inicio.css";
import { Link } from "react-router-dom";
import { ConfigImagens, Vigia, configuracaoDeImagens, gravarConfiguracaoDeImagens, verVigia } from "../api";
import { gravarAvancado, lerAvancado } from "../avancado";
import { AlternarTema } from "../componentes/AlternarTema";
import { mensagem } from "../componentes/imagensComum";
import { Idioma, gravarIdioma, lerIdioma, textos } from "../textos";

interface Campos {
  modelo: string;
  qualidade: string;
  preco: string;
}

const PROVEDORES = ["openai", "google"];

function paraCampos(config: ConfigImagens): Record<string, Campos> {
  return Object.fromEntries(
    PROVEDORES.map((p) => {
      const c = config.provedores?.[p] ?? {};
      return [p, { modelo: c.modelo ?? "", qualidade: c.qualidade ?? "", preco: c.preco_usd === undefined ? "" : String(c.preco_usd) }];
    }),
  );
}

export function Configuracoes() {
  const [config, setConfig] = useState<ConfigImagens | null>(null);
  const [provedor, setProvedor] = useState("openai");
  const [campos, setCampos] = useState<Record<string, Campos>>({});
  const [erro, setErro] = useState<string | null>(null);
  const [salvo, setSalvo] = useState(false);
  const [salvando, setSalvando] = useState(false);

  useEffect(() => {
    let vivo = true;
    configuracaoDeImagens()
      .then((c) => {
        if (!vivo) return;
        setConfig(c);
        setProvedor(PROVEDORES.includes(c.provedor) ? c.provedor : PROVEDORES[0]);
        setCampos(paraCampos(c));
      })
      .catch((x) => vivo && setErro(mensagem(x)));
    return () => {
      vivo = false;
    };
  }, []);

  function mudar(p: string, campo: keyof Campos, valor: string) {
    setSalvo(false);
    setCampos((cs) => ({ ...cs, [p]: { ...cs[p], [campo]: valor } }));
  }

  async function salvar() {
    setSalvo(false);
    const provedores: ConfigImagens["provedores"] = {};
    for (const p of PROVEDORES) {
      const c = campos[p];
      const preco = c.preco.trim() === "" ? NaN : Number(c.preco);
      if (!Number.isFinite(preco) || preco < 0) {
        setErro(`Informe o preço por imagem de ${p} (um número igual ou maior que zero).`);
        return;
      }
      provedores[p] = { modelo: c.modelo, qualidade: c.qualidade, preco_usd: preco };
    }
    setErro(null);
    setSalvando(true);
    try {
      const nova = await gravarConfiguracaoDeImagens(provedor, provedores);
      setConfig(nova);
      setSalvo(true);
    } catch (x) {
      setErro(mensagem(x));
    } finally {
      setSalvando(false);
    }
  }

  return (
    <main className="coluna">
      <p className="voltar">
        <Link to="/" className="alvo-inline">
          {textos().marca.voltar}
        </Link>
      </p>
      <h1>{textos().marca.ajustes}</h1>
      <PreferenciasDoPainel />
      <EpisodioNovo />
      {erro ? (
        <p role="alert" className="mensagem-erro">
          {erro}
        </p>
      ) : null}
      {salvo ? <p role="status">Configurações salvas.</p> : null}
      {config ? (
        <form
          className="configuracoes"
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            void salvar();
          }}
        >
          <h2>Imagens de IA</h2>
          <label>
            Provedor
            <select value={provedor} onChange={(e) => (setSalvo(false), setProvedor(e.target.value))}>
              {PROVEDORES.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </label>
          {PROVEDORES.map((p) => (
            <fieldset key={p}>
              <legend>{p}</legend>
              <label>
                Modelo ({p})
                <input type="text" value={campos[p]?.modelo ?? ""} onChange={(e) => mudar(p, "modelo", e.target.value)} />
              </label>
              <label>
                Qualidade ({p})
                <input
                  type="text"
                  value={campos[p]?.qualidade ?? ""}
                  onChange={(e) => mudar(p, "qualidade", e.target.value)}
                />
              </label>
              <label>
                Preço por imagem em US$ ({p})
                <input
                  type="number"
                  min="0"
                  step="0.001"
                  value={campos[p]?.preco ?? ""}
                  onChange={(e) => mudar(p, "preco", e.target.value)}
                />
              </label>
              <p className="chave">
                {config.chaves?.[p] ? "Conectado" : `Rode python -m esteira imagens conectar ${p}`}
              </p>
            </fieldset>
          ))}
          <button type="submit" disabled={salvando}>
            Salvar
          </button>
        </form>
      ) : null}
    </main>
  );
}

/** O que muda só nesta tela e neste navegador: o idioma e a edição avançada. */
function PreferenciasDoPainel() {
  const t = textos().preferencias;
  const [avancada, setAvancada] = useState(lerAvancado);
  return (
    <section aria-labelledby="titulo-painel" className="preferencias">
      <h2 id="titulo-painel">{t.titulo}</h2>
      <label>
        {t.idioma}
        <select
          defaultValue={lerIdioma()}
          onChange={(e) => {
            gravarIdioma(e.target.value as Idioma);
            window.location.reload();
          }}
        >
          <option value="pt">Português</option>
          <option value="en">English</option>
        </select>
      </label>
      <div className="tema">
        {t.tema}
        <AlternarTema />
      </div>
      <label className="opcao">
        <input
          type="checkbox"
          checked={avancada}
          onChange={(e) => {
            gravarAvancado(e.target.checked);
            setAvancada(e.target.checked);
          }}
        />
        {t.avancada}
      </label>
    </section>
  );
}

const dataEHora = (iso: string) =>
  new Date(iso).toLocaleString(lerIdioma() === "pt" ? "pt-BR" : "en", { dateStyle: "short", timeStyle: "short" });

/** A vigia, só para ver: ligar muda o agendador do computador, e isso é no terminal. Sem resposta, a seção não aparece. */
function EpisodioNovo() {
  const t = textos().vigia;
  const [vigia, setVigia] = useState<Vigia | null>(null);
  useEffect(() => {
    let vivo = true;
    verVigia()
      .then((v) => vivo && setVigia(v))
      .catch(() => undefined);
    return () => {
      vivo = false;
    };
  }, []);
  if (!vigia) return null;
  return (
    <section aria-labelledby="titulo-vigia" className="preferencias vigia">
      <h2 id="titulo-vigia">{t.titulo}</h2>
      <p>{vigia.ligada === null ? t.naoSei : vigia.ligada ? t.ligada : t.desligada}</p>
      {vigia.olhou || vigia.ligada ? (
        <p>
          {vigia.olhou ? t.olhou(dataEHora(vigia.olhou)) : t.nunca} {vigia.mensagem}
        </p>
      ) : null}
      {vigia.na_fila ? <p>{t.fila(vigia.na_fila, vigia.por_dia)}</p> : null}
      {vigia.videos.length ? (
        <>
          <h3 id="feitos-da-vigia">{t.feitos}</h3>
          <ul aria-labelledby="feitos-da-vigia">
            {vigia.videos.map((v) => (
              <li key={v.quando + v.titulo}>
                {v.pasta ? <Link to={`/episodios/${encodeURIComponent(v.pasta)}`}>{v.titulo}</Link> : v.titulo}
                <span className="suave-bloco">
                  {t.estados[v.estado] ?? v.estado}, {dataEHora(v.quando)}
                </span>
                {v.estado === "parou" ? <span className="suave-bloco">{v.motivo}</span> : null}
              </li>
            ))}
          </ul>
        </>
      ) : null}
      {vigia.ligada ? null : (
        <p>
          {vigia.canais ? null : `${t.semCanal} `}
          {t.comando} <code>{vigia.comando}</code>
        </p>
      )}
    </section>
  );
}
