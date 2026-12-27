/** "Edição avançada": desligada até a pessoa ligar. Ligada, a tela do corte é a de blocos. */
const CHAVE = "clipline.avancado";

export function lerAvancado(): boolean {
  try {
    return window.localStorage.getItem(CHAVE) === "1";
  } catch {
    return false;
  }
}

export function gravarAvancado(ligado: boolean) {
  try {
    if (ligado) window.localStorage.setItem(CHAVE, "1");
    else window.localStorage.removeItem(CHAVE);
  } catch {
    /* sem armazenamento: vale só nesta tela */
  }
}
