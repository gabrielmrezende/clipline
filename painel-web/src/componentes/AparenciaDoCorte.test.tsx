import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";
import { abrirAjuste, resposta } from "../testes/abrir";
import { AparenciaDoCorte } from "./AparenciaDoCorte";

const estilo = (nome: string, extra: object = {}) => ({
  nome, igual: false, gancho: true, pode: ["legenda-maior", "legenda-menor", "legenda-mais-alta", "sem-gancho"], imagem: `/a/${nome}.jpg`, ...extra,
});
let buscas: string[];

beforeEach(() => {
  buscas = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    buscas.push(url.split("/aparencia")[1]);
    return resposta({ em_uso: "podcast", gancho: "Eu era a segunda opção", tem_video: true,
      estilos: [estilo("podcast", { igual: !url.includes("ajuste") }), estilo("impacto"), estilo("sobrio", { cabe: false }), estilo("classico", { gancho: false })] });
  }));
});
afterEach(() => vi.unstubAllGlobals());

async function abrir(aoMontar = vi.fn(), ocupado = false) {
  render(<AparenciaDoCorte ep="Ep" n="2" sinal={0} ocupado={ocupado} aoMontar={aoMontar} />);
  expect(buscas).toEqual([]); // fechada, não gasta o ffmpeg desenhando amostra
  await abrirAjuste("Aparência");
  await screen.findByRole("radio", { name: /Podcast/ });
  return aoMontar;
}
const montar = () => screen.getByRole("button", { name: "Montar com esta aparência" });

describe("Aparência do corte", () => {
  it("começa no estilo em uso, sem nada para montar", async () => {
    await abrir();
    expect(screen.getByRole("radio", { name: /Podcast/ })).toHaveProperty("checked", true);
    expect(screen.getByText("O corte já está assim.")).toBeTruthy();
    expect(montar()).toHaveProperty("disabled", true);
    expect(screen.getByRole("button", { name: "Mais baixa" })).toHaveProperty("disabled", true); // já está no limite
  });

  it("outro estilo e dois toques na legenda viram uma montagem só", async () => {
    const aoMontar = await abrir();
    fireEvent.click(screen.getByRole("radio", { name: /Impacto/ }));
    fireEvent.click(screen.getByRole("button", { name: "Maior" }));
    fireEvent.click(screen.getByRole("button", { name: "Maior" }));
    fireEvent.click(screen.getByRole("checkbox", { name: /gancho/ }));
    await waitFor(() => expect(buscas[buscas.length - 1]).toBe("?ajuste=legenda-maior&ajuste=legenda-maior&ajuste=sem-gancho"));
    await waitFor(() => expect(montar()).toHaveProperty("disabled", false));
    expect(buscas).toHaveLength(2); // três toques seguidos, uma rodada de amostras
    fireEvent.click(montar());
    expect(aoMontar).toHaveBeenCalledWith(["estilo-impacto", "legenda-maior", "legenda-maior", "sem-gancho"]);
  });

  it("o estilo em uso não é mandado de novo, e Desfazer volta ao começo", async () => {
    const aoMontar = await abrir();
    fireEvent.click(screen.getByRole("button", { name: "Mais alta" }));
    await waitFor(() => expect(montar()).toHaveProperty("disabled", false));
    fireEvent.click(montar());
    expect(aoMontar).toHaveBeenCalledWith(["legenda-mais-alta"]);
    fireEvent.click(screen.getByRole("button", { name: "Desfazer" }));
    expect(await screen.findByText("O corte já está assim.")).toBeTruthy();
  });

  it("quando o gancho não cabe sem cobrir o rosto, diz isso no estilo escolhido", async () => {
    await abrir();
    expect(screen.queryByText(/para não cobrir o rosto/)).toBeNull();
    fireEvent.click(screen.getByRole("radio", { name: /Sóbrio/ }));
    expect(screen.getByText(/para não cobrir o rosto/)).toBeTruthy();
  });

  it("durante uma montagem, não pede outra", async () => {
    await abrir(vi.fn(), true);
    fireEvent.click(screen.getByRole("radio", { name: /Impacto/ }));
    expect(montar()).toHaveProperty("disabled", true);
  });
});
