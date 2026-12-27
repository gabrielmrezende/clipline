import { Component, ReactNode } from "react";
import { textos } from "../textos";

interface Estado {
  erro: Error | null;
}

/** Um erro de JavaScript numa tela vira uma mensagem com botão de recarregar, e não uma página em branco. */
export class ErroDaTela extends Component<{ children: ReactNode }, Estado> {
  state: Estado = { erro: null };

  static getDerivedStateFromError(erro: Error): Estado {
    return { erro };
  }

  render() {
    if (!this.state.erro) return this.props.children;
    const t = textos();
    return (
      <main className="coluna">
        <h1>{t.tela.quebrou}</h1>
        <p role="alert" className="mensagem-erro">
          {this.state.erro.message || t.erro}
        </p>
        <p>
          <button type="button" className="primario" onClick={() => location.reload()}>
            {t.tela.recarregar}
          </button>{" "}
          <a href="/">{t.tela.voltar}</a>
        </p>
      </main>
    );
  }
}
