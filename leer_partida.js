// Se ejecuta en el navegador de la app, con el informe de una partida ya abierto:
//   https://midwaymadness.org<nota>   (la «nota» que da buscar_guia.js)
// Da lo que la lista no muestra: Fragmento, Cetro y mejoras. Una partida por ronda, no más:
// la web bloquea por un rato. No pedir los datos por otra vía: solo los da a la página abierta.
const espera = (ms) => new Promise((r) => setTimeout(r, ms));
const texto = () => document.querySelector('main').innerText.replace(/\s+/g, ' ');
for (let i = 0; i < 20 && !/Aghanim's Shard/i.test(texto()); i++) await espera(300);
const t = texto();
const entre = (a, b) => (t.match(new RegExp(`${a}(.*?)(${b})`, 'i')) || [])[1]?.trim().slice(0, 900);
// Los engarces están plegados: innerText no los da, textContent sí.
const todo = document.querySelector('main').textContent.replace(/\s+/g, ' ');
const equipo = (todo.match(/Equipo y engarces(?:Expandir todo)?(.*?)Desglose de daño/i) || [])[1]?.slice(0, 3500);
({
  titulo: document.title,
  cetro: entre("Aghanim's Scepter", "Aghanim's Shard"),
  fragmento: (t.match(/Aghanim's Shard (Activo|No poseído)/i) || [])[1],
  recuerdos: entre('RECUERDOS \\d', 'EQUIPO Y ENGARCES'),
  equipo, // cada objeto seguido de los aumentos que lleva puestos
  mejoras: entre('MEJORAS DE HABILIDADES', 'GENERALES Y ARCANOS|Más builds'),
});
