import { afterEach, vi } from "vitest";
import { copiarTexto } from "./copiar";

const trocarClipboard = (value: unknown) => Object.defineProperty(window.navigator, "clipboard", { value, configurable: true });
const trocarComando = (value: unknown) => Object.defineProperty(document, "execCommand", { value, configurable: true });

afterEach(() => {
  trocarClipboard(undefined);
  trocarComando(undefined);
  document.body.innerHTML = "";
});

describe("copiarTexto", () => {
  it("usa o clipboard quando o navegador oferece", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    trocarClipboard({ writeText });
    await copiarTexto("oi");
    expect(writeText).toHaveBeenCalledWith("oi");
  });

  it.each([["sem clipboard, como no celular pela Wi-Fi", undefined], ["com a permissão negada", { writeText: vi.fn().mockRejectedValue(new Error("não")) }]])(
    "%s: copia por um campo, que some, e devolve o foco",
    async (_, clipboard) => {
      trocarClipboard(clipboard);
      const botao = document.createElement("button");
      document.body.append(botao);
      botao.focus();
      let selecionado = "";
      trocarComando(() => {
        const campo = document.querySelector("textarea")!;
        selecionado = campo.value.slice(campo.selectionStart, campo.selectionEnd);
        return true;
      });
      await copiarTexto("linha 1\nlinha 2 #ação");
      expect(selecionado).toBe("linha 1\nlinha 2 #ação");
      expect(document.querySelector("textarea")).toBeNull();
      expect(document.activeElement).toBe(botao);
    },
  );

  it("avisa quando nenhum jeito funciona", async () => {
    trocarComando(() => false);
    await expect(copiarTexto("x")).rejects.toThrow();
    expect(document.querySelector("textarea")).toBeNull();
  });
});
