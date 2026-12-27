import { fireEvent, screen } from "@testing-library/react";

export const resposta = (corpo: unknown, status = 200) =>
  new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } });

/** Abre uma parte da tela do corte. O jsdom não dispara o `toggle` do <details> sozinho. */
export async function abrirAjuste(titulo: string) {
  const caixa = (await screen.findByText(titulo, { selector: "summary" })).closest("details")!;
  caixa.open = true;
  fireEvent(caixa, new Event("toggle"));
  return caixa;
}
