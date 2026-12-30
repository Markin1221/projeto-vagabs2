"use client";
import Link from "next/link";
import { ligado, useConfig } from "../config";
import { OPERACOES } from "./operacoes";

// Central de operações: um cartão por operação de operacoes.js que estiver ligada no servidor.
export default function Central() {
  const { modulos } = useConfig();
  const operacoes = OPERACOES.filter((o) => ligado(modulos, o.href));
  return (
    <section className="painel">
      <div className="painel-cab"><h2>Operações</h2><p>{operacoes.length} operação(ões) ativa(s). Escolha uma para abrir.</p></div>
      <div className="sec-ops">
        {operacoes.map((o) => (
          <Link key={o.href} href={o.href} className="sec-op">
            <span className="sec-op-cod">{o.codigo} · ativa</span>
            <b>{o.nome}</b>
            <span className="sec-op-desc">{o.desc}</span>
            <span className="sec-op-ir">Abrir dossiê →</span>
          </Link>))}
      </div>
    </section>
  );
}
