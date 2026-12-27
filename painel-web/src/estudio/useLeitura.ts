import { useCallback, useEffect, useRef, useState } from "react";
import { frase } from "../frase";

/** Lê uma vez ao abrir a tela, e de novo quando pedirem. */
export function useLeitura<T>(ler: () => Promise<T>) {
  const [dados, setDados] = useState<T | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const leitura = useRef(ler);
  leitura.current = ler;
  const vivo = useRef(true);
  const deNovo = useCallback(async () => {
    try {
      const novo = await leitura.current();
      if (!vivo.current) return;
      setDados(novo);
      setErro(null);
    } catch (x) {
      if (vivo.current) setErro(frase(x));
    }
  }, []);
  useEffect(() => {
    vivo.current = true;
    void deNovo();
    return () => {
      vivo.current = false;
    };
  }, [deNovo]);
  return { dados, erro, ler: deNovo, setDados };
}

/** Verdadeiro quando a tela cabe na medida. Sem `matchMedia` (nos testes), vale o computador. */
export function useMedida(medida: string): boolean {
  const [cabe, setCabe] = useState(() => window.matchMedia?.(medida)?.matches ?? true);
  useEffect(() => {
    const lista = window.matchMedia?.(medida);
    if (!lista) return;
    const mudou = () => setCabe(lista.matches);
    mudou();
    lista.addEventListener("change", mudou);
    return () => lista.removeEventListener("change", mudou);
  }, [medida]);
  return cabe;
}
