// Se ejecuta en el navegador de la app, con esta página ya abierta:
//   https://midwaymadness.org/es/builds?hero=<slug>
// Busca las partidas publicadas que más se parecen a la tuya: mismos recuerdos y objetos.
// El Fragmento, el Cetro y las mejoras no salen aquí: abre la «nota» de una y usa leer_partida.js.
// Antes de ejecutarlo, cambia las dos listas. Recuerdos, como los escribe la web en su filtro.
const RECUERDOS = ['Training Scope', 'Gatling Core'];
const OBJETOS = ['Dédalo', 'Lanza Dragón']; // los que ya tienes, sin contar botas básicas
const PAGINAS = 3; // la web bloquea por un rato si se le pide mucho seguido

const espera = (ms) => new Promise((r) => setTimeout(r, ms));
const tarjetas = () => [...document.querySelectorAll('main article[data-live-card]')];
const huella = () => tarjetas().map((t) => t.querySelector('h2')?.id).join();
const pulsar = async (e) => {
  const antes = huella();
  e.click();
  for (let i = 0; i < 25 && huella() === antes; i++) await espera(200);
  await espera(300);
};
for (let i = 0; i < 20 && !tarjetas().length; i++) await espera(300);

const boton = (r) => [...document.querySelectorAll('button[data-souvenir-filter]')]
  .find((x) => x.querySelector('.souvenir-filter-name')?.textContent.trim() === r);
const sin_filtro = RECUERDOS.filter((r) => !boton(r));
const usados = RECUERDOS.filter((r) => boton(r));
for (const r of usados) if (boton(r).getAttribute('aria-pressed') !== 'true') await pulsar(boton(r));
while (usados.length > 1 && tarjetas().length < 3) await pulsar(boton(usados.pop())); // muy pocas: quita el último

const leer = (t) => {
  const dato = (k) => [...t.querySelectorAll('dt')].find((d) => d.textContent === k)?.nextElementSibling?.textContent;
  return {
    titulo: t.querySelector('h2')?.textContent,
    dificultad: Number(t.querySelector('[data-pb-difficulty]')?.dataset.pbDifficulty),
    muertes: Number(dato('Muertes')),
    recuerdos: [...t.querySelectorAll('[aria-label="Recuerdos"] img')].map((i) => i.title.split(' · ')[0]),
    objetos: [...t.querySelectorAll('img[data-item-id]')].map((i) => i.alt),
    nota: t.querySelector('a[data-pb-source]')?.pathname,
  };
};
const builds = new Map();
for (let p = 1; ; p++) {
  for (const t of tarjetas()) { const b = leer(t); builds.set(b.nota, b); }
  const sig = [...document.querySelectorAll('main a, main button')]
    .find((x) => x.textContent.trim().startsWith('Siguiente') && !x.disabled && x.getAttribute('aria-disabled') !== 'true');
  if (p >= PAGINAS || !sig) break;
  await espera(800);
  await pulsar(sig);
}

const lista = [...builds.values()];
const contar = (l, campo, quitar = []) => {
  const n = {};
  for (const b of l) for (const o of new Set(b[campo])) if (!quitar.includes(o)) n[o] = (n[o] || 0) + 1;
  return Object.entries(n).sort((a, b) => b[1] - a[1]).slice(0, 12).map(([o, c]) => `${o} ${c}/${l.length}`);
};
const comunes = (b) => OBJETOS.filter((o) => b.objetos.includes(o)).length;
const orden = [...lista].sort((a, b) => a.muertes - b.muertes);
const mas_parecidas = [...lista].sort((a, b) => comunes(b) - comunes(a) || a.muertes - b.muertes).slice(0, 5);

({
  sin_filtro,
  recuerdos_usados: usados,
  total: lista.length,
  objetos: contar(lista, 'objetos'),
  mueren_menos: contar(orden.slice(0, Math.ceil(orden.length / 2)), 'objetos'),
  otros_recuerdos: contar(lista, 'recuerdos', usados),
  mas_parecidas,
});
