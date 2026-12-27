import { afterEach } from "vitest";
import { cleanup } from "@testing-library/react";

// O navegador de mentira (jsdom) diz que é em inglês; os testes leem as telas em português.
Object.defineProperty(window.navigator, "language", { value: "pt-BR", configurable: true });

afterEach(() => cleanup());
