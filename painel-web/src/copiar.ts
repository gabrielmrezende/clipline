/** Copia o texto. Pela Wi-Fi o painel abre em http, onde o navegador do celular não oferece `navigator.clipboard`: aí a
 * cópia sai de um campo selecionado. Lança erro se nenhum dos dois jeitos funcionar. */
export async function copiarTexto(texto: string): Promise<void> {
  if (navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(texto);
      return;
    } catch {
      /* sem permissão: tenta pelo campo */
    }
  }
  const antes = document.activeElement as HTMLElement | null;
  const campo = document.createElement("textarea");
  campo.value = texto;
  campo.readOnly = true; // no celular, sem abrir o teclado
  campo.style.cssText = "position:fixed;top:0;left:0;opacity:0;font-size:16px";
  document.body.append(campo);
  campo.select();
  campo.setSelectionRange(0, texto.length);
  const copiou = document.execCommand?.("copy") ?? false;
  campo.remove();
  antes?.focus?.({ preventScroll: true });
  if (!copiou) throw new Error("não copiou");
}
