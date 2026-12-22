"use client";
import { useEffect, useRef, useState } from "react";

// O visor de PDF do navegador (iframe) não conta em que página a pessoa está. Aqui o PDF é desenhado com o pdf.js,
// página por página, e assim dá para saber qual recibo está na tela e trocar o funcionário junto.

let pdfjsPromessa;
function carregarPdfjs() {
  if (!pdfjsPromessa) {
    // build "legacy": funciona também em navegadores mais antigos do escritório
    pdfjsPromessa = import("pdfjs-dist/legacy/build/pdf.mjs").then((pdfjs) => {
      // o worker é copiado para public/ no "npm install" (postinstall): o empacotador do Next não aceita esse arquivo
      pdfjs.GlobalWorkerOptions.workerSrc = "/pdf.worker.min.mjs";
      return pdfjs;
    });
  }
  return pdfjsPromessa;
}

const documentos = new Map(); // url → promessa do documento (o mesmo PDF abre uma vez só, no painel e na tela grande)
function abrir(url) {
  if (!documentos.has(url)) documentos.set(url, carregarPdfjs().then((pdfjs) => pdfjs.getDocument(url).promise));
  return documentos.get(url);
}

function Pagina({ doc, indice, largura, altura, raiz }) {
  const tela = useRef(null);
  const feito = useRef(0); // largura com que a página já foi desenhada
  const [perto, setPerto] = useState(false);

  useEffect(() => {
    const io = new IntersectionObserver(([e]) => setPerto(e.isIntersecting), { root: raiz.current, rootMargin: "800px 0px" });
    io.observe(tela.current.parentElement);
    return () => io.disconnect();
  }, [raiz]);

  useEffect(() => {
    if (!perto || !largura || feito.current === largura) return;
    let tarefa;
    let vivo = true;
    doc.getPage(indice + 1).then((pg) => {
      if (!vivo) return;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const v = pg.getViewport({ scale: (largura / pg.getViewport({ scale: 1 }).width) * dpr });
      const c = tela.current;
      c.width = Math.floor(v.width);
      c.height = Math.floor(v.height);
      tarefa = pg.render({ canvasContext: c.getContext("2d"), viewport: v });
      return tarefa.promise.then(() => { if (vivo) feito.current = largura; });
    }).catch(() => {});
    return () => { vivo = false; tarefa?.cancel(); };
  }, [perto, largura, doc, indice]);

  return (
    <div className="cf-visor-pag" data-pagina={indice} style={{ width: largura, height: altura }}>
      <canvas ref={tela} style={{ width: largura, height: altura }} aria-label={`Página ${indice + 1}`} />
    </div>
  );
}

// alvo = {pagina (começa em 0), vez}: quando "vez" muda (escolheu na lista), o visor rola até a página. A página
// sozinha muda também quando ela rola o PDF; aí o visor não mexe, mas a tela grande já abre nela.
// aoVerPagina(indice) é chamado quando a pessoa rola o PDF e outra página passa a ocupar o meio da tela.
export default function VisorPdf({ url, alvo, aoVerPagina, titulo }) {
  const caixa = useRef(null);
  const [doc, setDoc] = useState(null);
  const [proporcao, setProporcao] = useState(1.414);
  const [largura, setLargura] = useState(0);
  const [erro, setErro] = useState(false);
  const ignorarAte = useRef(0);
  const ultima = useRef(-1);
  const espera = useRef(null);
  const aviso = useRef(aoVerPagina);
  aviso.current = aoVerPagina;

  useEffect(() => {
    let vivo = true;
    setDoc(null); setErro(false);
    abrir(url).then(async (d) => {
      const v = (await d.getPage(1)).getViewport({ scale: 1 });
      if (vivo) { setProporcao(v.height / v.width); setDoc(d); }
    }).catch(() => vivo && setErro(true));
    return () => { vivo = false; };
  }, [url]);

  useEffect(() => {
    const ro = new ResizeObserver(([e]) => setLargura(Math.max(0, Math.floor(e.contentRect.width) - 16)));
    ro.observe(caixa.current);
    return () => ro.disconnect();
  }, []);

  // escolheu na lista (ou Anterior/Próximo): rola até a página dele sem disparar a troca de volta
  useEffect(() => {
    if (!doc || !largura || alvo?.pagina == null) return;
    const el = caixa.current?.querySelector(`[data-pagina="${alvo.pagina}"]`);
    if (!el) return;
    ignorarAte.current = Date.now() + 500;
    ultima.current = alvo.pagina;
    caixa.current.scrollTop = el.offsetTop - 8;
  }, [doc, largura, alvo?.vez]); // eslint-disable-line react-hooks/exhaustive-deps -- a página sozinha não rola o visor

  function rolou() {
    if (Date.now() < ignorarAte.current) return;
    const c = caixa.current;
    const meio = c.scrollTop + c.clientHeight / 2;
    const pags = c.querySelectorAll(".cf-visor-pag");
    let idx = -1;
    for (const p of pags) { if (p.offsetTop <= meio) idx = Number(p.dataset.pagina); else break; }
    if (idx < 0 || idx === ultima.current) return;
    ultima.current = idx;
    clearTimeout(espera.current);
    espera.current = setTimeout(() => aviso.current?.(idx), 150); // espera parar de passar páginas
  }
  useEffect(() => () => clearTimeout(espera.current), []);

  const altura = Math.round(largura * proporcao);
  return (
    <div className="cf-visor" ref={caixa} onScroll={rolou} role="region" aria-label={titulo}>
      {erro && <p className="msg ruim">Não consegui mostrar o PDF aqui. Use “Abrir o PDF em outra aba”.</p>}
      {!doc && !erro && <p className="mudo cf-visor-carregando"><span className="giro" /> Abrindo o PDF…</p>}
      {doc && largura > 0 && Array.from({ length: doc.numPages }, (_, i) => (
        <Pagina key={i} doc={doc} indice={i} largura={largura} altura={altura} raiz={caixa} />))}
    </div>
  );
}
