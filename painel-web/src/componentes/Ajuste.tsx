import "./ajuste.css";
import { ReactNode, useState } from "react";

/** Uma parte da tela do corte que só abre, e só busca os dados, quando a pessoa quer mexer nela. */
export function Ajuste({ titulo, classe = "", children }: { titulo: string; classe?: string; children: ReactNode }) {
  const [abriu, setAbriu] = useState(false);
  return (
    <details className={`ajuste ${classe}`.trim()} onToggle={(e) => e.currentTarget.open && setAbriu(true)}>
      <summary>
        {titulo}
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.25" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
          <path d="M5 9l7 7 7-7" />
        </svg>
      </summary>
      {abriu ? <div className="ajuste-dentro">{children}</div> : null}
    </details>
  );
}
