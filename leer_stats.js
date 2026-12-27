// Se ejecuta en el navegador de la app, con esta página ya abierta:
//   https://midwaystats.com/hero/<slug>/augments   (o /items, /items/bought, /souvenirs)
// Filtra por la dificultad de la partida y da la tabla. «base» es la ventaja en puntos frente a la
// media de esa dificultad: es lo que se compara, no el % de victorias.
const DIFICULTAD = '5';
const espera = (ms) => new Promise((r) => setTimeout(r, ms));
const niveles = () => [...document.querySelectorAll('button')].filter((b) => /^[1-6]$/.test(b.textContent.trim()));
for (let i = 0; i < 30 && !(niveles().length && document.querySelector('tbody tr')); i++) await espera(300);
for (const n of ['1', '2', '3', '4', '5', '6']) {
  const b = niveles().find((x) => x.textContent.trim() === n);
  if (b && b.classList.contains('on') !== (n === DIFICULTAD)) { b.click(); await espera(400); }
}
await espera(2500);
({
  dificultad: niveles().filter((b) => b.classList.contains('on')).map((b) => b.textContent.trim()),
  muestra: (document.body.innerText.match(/([\d,.]+)\s+SAMPLED RUNS/i) || [])[1],
  columnas: [...document.querySelectorAll('thead th')].map((e) => e.innerText.trim()),
  filas: [...document.querySelectorAll('tbody tr')].map((f) =>
    [...f.querySelectorAll('td,th')].map((c) => c.innerText.trim().replace(/\s+/g, ' ')).filter(Boolean).join(' | ')),
});
