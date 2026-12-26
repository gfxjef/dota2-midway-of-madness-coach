// Se ejecuta en el navegador de la app, con esta página ya abierta:
//   https://midwaymadness.org/es/run-advisor?hero=<slug>
// Marca los recuerdos que tiene el jugador y devuelve la ruta que la web ajusta a ellos.
// Antes de ejecutarlo, cambia la lista por los recuerdos de la captura, como los escribe la web.
const RECUERDOS = ['Drum Magazine'];

const espera = (ms) => new Promise((r) => setTimeout(r, ms));
const raiz = () => [...document.querySelectorAll('*')]
  .find((e) => e.shadowRoot?.querySelector('button'))?.shadowRoot;
for (let i = 0; i < 30 && !raiz()?.textContent.includes('MOCHILA ACUMULADA'); i++) await espera(300);
const R = raiz();
const rotulo = (b) => (b.getAttribute('aria-label') || b.innerText).trim().replace(/\s+/g, ' ');
const texto = () => [...R.children].filter((e) => e.tagName !== 'STYLE').map((e) => e.innerText)
  .join('\n').split('\n').map((l) => l.trim()).filter((l) => l && l !== '✓' && l !== '+').join(' | ');
const entre = (t, desde, hasta) => {
  const i = t.indexOf(desde);
  if (i < 0) return '';
  const j = t.indexOf(hasta, i);
  return t.slice(i, j < 0 ? undefined : j);
};
const pulsar = async (prueba) => {
  const b = [...R.querySelectorAll('button')].filter((x) => x.offsetParent).find((x) => prueba(rotulo(x)));
  if (b) { b.click(); await espera(600); }
  return !!b;
};

const salida = { no_encontrados: [], etapas: {}, rutas: [] };
for (const nombre of RECUERDOS) {
  if (entre(texto(), 'Elegidos', 'Comparar').includes(nombre)) continue;
  if (!(await pulsar((r) => r.startsWith(nombre)))) salida.no_encontrados.push(nombre);
}
for (let i = 0; i < 15 && !texto().includes('Ajustado'); i++) await espera(300);
const t = texto();
salida.elegidos = entre(t, 'Elegidos', 'Comparar');
salida.siguientes_recuerdos = entre(t, 'Marca hasta 3', 'Ventana flotante');
salida.ruta = entre(t, 'Ajustado', 'HABILIDAD PRINCIPAL');
salida.mejoras = entre(t, 'MEJORAS PRIORITARIAS', 'Builds de comunidad');

const leerEtapa = async (etapa) => {
  if (!(await pulsar((r) => r.endsWith(etapa)))) return null;
  await pulsar((r) => r.startsWith('Ver los '));
  const e = texto();
  return {
    mochila: entre(e, 'MOCHILA ACUMULADA', 'COMPRAR AHORA'),
    comprar: entre(e, 'COMPRAR AHORA', 'MEJORAS PRIORITARIAS'),
  };
};
for (const etapa of ['Acto 1 · Inicio', 'Acto 2 · Núcleo', 'Acto 3 · Impulso', '6 huecos completos']) {
  salida.etapas[etapa] = await leerEtapa(etapa);
}

// Otras rutas ganadoras con estos recuerdos: lo que se repite entre ellas es lo más seguro de guardar.
const abrirRutas = () => pulsar((r) => r.startsWith('Cambiar build'));
const opciones = () => [...R.querySelectorAll('button')].filter((x) => x.offsetParent && /Dif\. \d/.test(rotulo(x)));
const objetos = (mochila) => mochila.split(' | ').filter((_, i, a) => a[i + 1]?.startsWith('Falta '));
const piezas = (comprar) => comprar.split(' | ')
  .filter((x, i, a) => /^(×\d|[\d,]+)$/.test(a[i + 1] || '') && !/^[×\d]/.test(x) && !/^(COMPRAR|Falta|Total|Componentes|Pergaminos)/.test(x));
await abrirRutas();
const total = Math.min(opciones().length, 6);
for (let i = 0; i < total; i++) {
  if (!opciones().length) await abrirRutas();
  const b = opciones()[i];
  if (!b) break;
  const nombre = rotulo(b);
  b.click();
  await espera(600);
  const e = await leerEtapa('6 huecos completos');
  if (e) salida.rutas.push({ nombre, objetos: objetos(e.mochila), piezas: piezas(e.comprar) });
}
const contar = (campo) => {
  const n = {};
  for (const r of salida.rutas) for (const x of new Set(r[campo])) n[x] = (n[x] || 0) + 1;
  return Object.entries(n).sort((a, b) => b[1] - a[1]).map(([x, c]) => `${x} ${c}/${salida.rutas.length}`);
};
salida.objetos_por_rutas = contar('objetos');
salida.piezas_por_rutas = contar('piezas');
salida;
