// Se ejecuta en el navegador de la app, con esta página ya abierta (cualquier héroe):
//   https://midwaystats.com/hero/<slug>
// Lee los datos que carga la propia página, para un héroe y una dificultad. Cada línea: nombre,
// ventaja en puntos frente a la media de esa dificultad y partidas. Con menos de 60 no se muestra.
const DIFICULTAD = 5;
const slug = location.pathname.split('/')[2];
const plano = (s) => s.toLowerCase().replace(/['’]/g, '').replace(/[^a-z]+/g, '-');
const leer = (u) => fetch(u).then((r) => { if (!r.ok) throw new Error(`${u}: ${r.status}`); return r.json(); });
const heroe = (await leer('/data/heroes.json')).heroes.find((h) => plano(h.name) === slug);
if (!heroe) throw new Error(`Héroe no encontrado: ${slug}`);
const d = await leer(`/data/levels/${DIFICULTAD}/heroes/${heroe.hero_id}.json`);
const recetas = Object.values(await leer('/data/items.json'));
const receta = (n) => (recetas.find((i) => i.name === n)?.recipe || []).map((p) => p.name).filter((p) => p !== 'Recipe');
const tabla = (filas, media, tope) => filas.filter((f) => f.runs >= 60)
  .map((f) => [f.name, 100 * (f.win_rate - media), f.runs])
  .sort((a, b) => b[1] - a[1]).slice(0, tope)
  .map(([n, v, r]) => `${n} ${v > 0 ? '+' : ''}${v.toFixed(1)} (${r})`);
({
  heroe: d.name, dificultad: d.level, partidas: d.runs, media: `${(100 * d.win_rate).toFixed(1)} %`, actualizado: d.updated,
  masUsados: [...d.souvenirs.starting].sort((a, b) => b.runs - a.runs).slice(0, 4).map((s) => s.name), // casi siempre los propios
  souvenirsIniciales: tabla(d.souvenirs.starting, d.souvenirs.win_rate, 25),
  souvenirsPosteriores: tabla(d.souvenirs.later, d.souvenirs.later_win_rate, 15),
  aumentos: tabla(d.augments.rows, d.augments.win_rate, 45),
  objetos: tabla(d.items.final, d.items.win_rate, 30),
  recetas: d.items.final.filter((o) => o.runs >= 60 && receta(o.name).length).map((o) => `${o.name} = ${receta(o.name).join(' + ')}`),
  fragmento: d.shard, cetro: d.scepter,
});
