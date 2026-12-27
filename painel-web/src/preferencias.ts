/** A última escolha sobre as fotos, guardada neste navegador. Começa ligada: a opção fica à vista, ao lado do botão. */
const FOTOS = "clipline.fotos";

export function lerFotos(): boolean {
  try {
    return window.localStorage.getItem(FOTOS) !== "0";
  } catch {
    return true;
  }
}

export function gravarFotos(ligadas: boolean) {
  try {
    window.localStorage.setItem(FOTOS, ligadas ? "1" : "0");
  } catch {
    /* sem armazenamento: vale só nesta tela */
  }
}
