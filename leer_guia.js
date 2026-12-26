// Se ejecuta en el navegador de la app, con esta página ya abierta:
//   https://midwaymadness.org/es/run-advisor?hero=<slug>
// Recorre las builds del héroe y sus 4 etapas, y devuelve el texto de cada una.
const espera = (ms) => new Promise((r) => setTimeout(r, ms));
const raiz = () => [...document.querySelectorAll('*')]
  .find((e) => e.shadowRoot?.querySelector('button'))?.shadowRoot;
for (let i = 0; i < 30 && !raiz()?.textContent.includes('MOCHILA ACUMULADA'); i++) await espera(300);
const R = raiz();
const rotulo = (b) => (b.getAttribute('aria-label') || b.innerText).trim().replace(/\s+/g, ' ');
const texto = () => [...R.children].filter((e) => e.tagName !== 'STYLE').map((e) => e.innerText)
  .join('\n').split('\n').map((l) => l.trim()).filter((l) => l && l !== '✓' && l !== '+').join('\n');
const entre = (t, desde, hasta) => {
  const i = t.indexOf(desde);
  if (i < 0) return '';
  const j = t.indexOf(hasta, i);
  return t.slice(i, j < 0 ? undefined : j).split('\n').join(' | ');
};
const pulsar = async (prueba) => {
  const b = [...R.querySelectorAll('button')].filter((x) => x.offsetParent).find((x) => prueba(rotulo(x)));
  if (b) { b.click(); await espera(400); }
  return !!b;
};

const lineas = texto().split('\n');
const heroe = lineas[lineas.findIndex((l) => /^7\.\d+\w?$/.test(l)) - 1];
const nombres = entre(texto(), 'BUILDS', 'RECUERDOS DE LA PARTIDA').split(' | ').slice(2);
const salida = { heroe, version: (texto().match(/7\.\d+\w? · \d{4}-\d{2}-\d{2}/) || [''])[0], builds: [] };

await pulsar((r) => r.includes('Ver detalles'));
for (let i = 0; i + 2 < nombres.length; i += 3) {
  const nombre = nombres.slice(i, i + 3).join(' ');
  await pulsar((r) => r === nombre);
  const t = texto();
  const build = {
    nombre,
    recuerdos: entre(t, 'Marca hasta 3', 'Ventana flotante'),
    habilidad: entre(t, 'HABILIDAD PRINCIPAL', 'Todas las habilidades'),
    metas_y_claves: entre(t, 'METAS DE LA BUILD', 'POR QUÉ ESTOS OBJETOS'),
    etapas: {},
  };
  for (const etapa of ['1 Acto 1', '2 Acto 2', '3 Acto 3', '4 6 huecos']) {
    if (!(await pulsar((r) => r.startsWith(etapa)))) continue;
    await pulsar((r) => r.startsWith('Ver los '));
    const e = texto();
    build.etapas[etapa] = {
      mochila: entre(e, 'MOCHILA ACUMULADA', 'COMPRAR AHORA'),
      comprar: entre(e, 'COMPRAR AHORA', 'MEJORAS PRIORITARIAS'),
      plan: entre(e, 'PLAN POR ACTOS', 'METAS DE LA BUILD'),
    };
  }
  salida.builds.push(build);
}

if (await pulsar((r) => r === 'Niveles')) {
  await espera(500);
  const filtro = [...R.querySelectorAll('select')]
    .find((s) => [...s.options].some((o) => o.text === 'Todos los héroes'));
  const opcion = filtro && [...filtro.options].find((o) => o.text.startsWith(heroe));
  if (opcion) {
    filtro.value = opcion.value;
    filtro.dispatchEvent(new Event('change', { bubbles: true }));
    await espera(600);
    salida.todos_los_recuerdos = entre(texto(), 'Niveles de recuerdos', 'Cerrar');
  }
}
salida;
