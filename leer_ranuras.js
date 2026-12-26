// Se ejecuta en el navegador de la app, con esta página ya abierta:
//   https://midwaymadness.org/es/antiques
// Cuántos huecos de aumento tiene cada objeto y su nivel. Pon en OBJETOS los del plan;
// vacío devuelve todos.
const OBJETOS = [];
const espera = (ms) => new Promise((r) => setTimeout(r, ms));
const tarjetas = () => [...document.querySelectorAll('article.mm-ant-scan')];
for (let i = 0, antes = -1; i < 30 && (tarjetas().length !== antes || i < 5); i++) {
  antes = tarjetas().length;
  scrollTo(0, document.body.scrollHeight);
  await espera(350);
}
const plano = (s) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const todos = tarjetas().map((a) => ({
  nombre: a.getAttribute('aria-label'),
  ranuras: parseInt(a.querySelector('.mm-ant-slot-badge')?.title.match(/\d+/)?.[0] ?? '', 10) || null,
  nivel: a.querySelector('.mm-ant-tier-badge')?.dataset.tier || null,
}));
const pedidos = OBJETOS.map(plano);
({
  leidos: todos.length,
  objetos: pedidos.length ? todos.filter((o) => pedidos.includes(plano(o.nombre))) : todos,
  no_encontrados: OBJETOS.filter((o) => !todos.some((x) => plano(x.nombre) === plano(o))),
});
