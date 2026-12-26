// Se ejecuta en el navegador de la app, con esta página ya abierta:
//   https://midwaymadness.org/es/heroes/<slug>
// Aumentos de cada habilidad con su valor por rareza (común/poco común/raro/legendario)
// y qué puede salir en la tienda de este héroe.
const espera = (ms) => new Promise((r) => setTimeout(r, ms));
const texto = () => document.querySelector('main').innerText.replace(/\n+/g, '\n');
const pestana = async (vista) => {
  document.querySelector(`[data-mm-view="${vista}"]`)?.click();
  await espera(700);
};
for (let i = 0; i < 20 && !document.querySelector('[data-mm-view="shop"]'); i++) await espera(300);
const heroe = document.querySelector('main h1')?.textContent.trim();
const lineas = texto().split('\n');
const aumentos = {};
lineas.forEach((l, i) => {
  if (/^\S.* · .+/.test(l) && /^[\d.,%/ ]+$/.test(lineas[i + 1] || '')) aumentos[l] = lineas[i + 1];
});
await pestana('shop');
const t = texto();
const entre = (a, b) => {
  const i = t.indexOf(a), j = t.indexOf(b, i);
  return i < 0 || j < 0 ? [] : t.slice(i, j).split('\n').slice(2).filter(Boolean);
};
({
  heroe, aumentos,
  antiguedades: entre('Catálogo de antigüedades', 'Equipamiento regular'),
  objetos: entre('Equipamiento regular', 'Ofertas públicas'),
  ofertas: entre('Ofertas públicas', 'Exclusivo de evento'),
});
