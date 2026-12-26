// Se ejecuta en el navegador de la app, con esta página ya abierta:
//   https://midwaymadness.org/es/npcs
// Qué ofrece cada personaje entre salas y qué elegir, según la guía. Va resumido al plan
// de la partida (PERSONAJES): sin eso el analista contesta «La guía no lo cubre».
const espera = (ms) => new Promise((r) => setTimeout(r, ms));
const fichas = () => [...document.querySelectorAll('main article')]
  .filter((a) => a.querySelectorAll('h3').length === 1 && /Estrategia en dificultad alta/.test(a.innerText));
for (let i = 0; i < 20 && !fichas().length; i++) await espera(300);
const vistos = new Map();
for (const a of fichas()) {
  const t = a.innerText.replace(/\s+/g, ' ');
  const nombre = a.querySelector('h3').textContent.trim();
  if (vistos.has(nombre)) continue;
  const [, resto = ''] = t.split(/Opciones y valores [\d.a-z]+/i);
  const [opciones, estrategia = ''] = resto.split('Estrategia en dificultad alta');
  vistos.set(nombre, { nombre, opciones: opciones.trim(), estrategia: estrategia.trim() });
}
[...vistos.values()];
