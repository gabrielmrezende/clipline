/** Os endereços que o Início também usa, sem trazer junto os textos do Estúdio. */
export const RAIZ = "/api/estudio";
export const miniatura = (skill: string, momento: number, idioma: string) =>
  `${RAIZ}/skills/${encodeURIComponent(skill)}/miniatura.webp?momento=${momento}&idioma=${idioma}`;
