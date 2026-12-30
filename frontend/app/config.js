"use client";
import { createContext, createElement, useCallback, useContext, useEffect, useState } from "react";

const Ctx = createContext({ dicas: true, setDicas: () => {}, modulos: null });
const CHAVE = "vagabs-dicas";

// O módulo da tela `href` está ligado no servidor (backend/modulos.txt)? O nome dele é o fim do endereço.
// Sem lista (servidor ainda na versão anterior), vale tudo.
export const ligado = (modulos, href) => !modulos || modulos.includes(href.split("/").pop());

// Preferências da pessoa, guardadas neste navegador (localStorage): valem toda vez que o sistema abrir.
export function ConfigProvider({ modulos = null, children }) {
  const [dicas, setDicasEstado] = useState(true);
  useEffect(() => { try { const v = localStorage.getItem(CHAVE); if (v !== null) setDicasEstado(v === "1"); } catch {} }, []);
  const setDicas = useCallback((v) => { setDicasEstado(v); try { localStorage.setItem(CHAVE, v ? "1" : "0"); } catch {} }, []);
  return createElement(Ctx.Provider, { value: { dicas, setDicas, modulos } }, children);
}
export const useConfig = () => useContext(Ctx);
