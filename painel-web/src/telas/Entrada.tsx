import { FormEvent, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { ErroApi, enviarJson } from "../api";
import { doServidor } from "../servidor";
import { textos } from "../textos";

export function Entrada() {
  const t = textos().entrar;
  const [codigo, setCodigo] = useState("");
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  const navegar = useNavigate();
  const [busca] = useSearchParams();
  const pedida = busca.get("volta") ?? "";
  // Só caminhos do próprio painel: "/x" sim; "//outro.site" e "/\\outro" não (redirecionamento aberto).
  const volta = /^\/(?![\/\\])/.test(pedida) ? pedida : "/";

  async function entrar(e: FormEvent) {
    e.preventDefault();
    setEnviando(true);
    setErro(null);
    try {
      await enviarJson("/api/entrar", "POST", { codigo });
      navegar(volta);
    } catch (x) {
      setErro(x instanceof ErroApi ? doServidor(x.detail) : t.falhou);
    } finally {
      setEnviando(false);
    }
  }

  return (
    <main className="coluna estreita entrada">
      <h1>{t.titulo}</h1>
      <form onSubmit={entrar}>
        <label htmlFor="codigo">{t.codigo}</label>
        <input
          id="codigo"
          type="password"
          autoComplete="off"
          value={codigo}
          onChange={(e) => setCodigo(e.target.value)}
        />
        <button type="submit" disabled={enviando || !codigo}>
          {t.titulo}
        </button>
        {erro ? (
          <p role="alert" className="mensagem-erro">
            {erro}
          </p>
        ) : null}
      </form>
    </main>
  );
}
