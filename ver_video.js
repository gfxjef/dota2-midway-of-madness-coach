// Se ejecuta en el navegador de la app, con esta página ya abierta:
//   https://midwaymadness.org/es/highlights/<slug>-boss-clear
// Tapa la página con cuadros del video; después se toma una captura para verlos.
// DETALLE = false: escena completa. true: inventario y recuerdos (izquierda) y minimapa (derecha).
const DETALLE = true;
const SEGUNDOS = [12, 24, 39, 48, 54];
const v = document.querySelector('video');
v.muted = true;
if (v.readyState < 2) {
  v.preload = 'auto';
  v.load();
  await new Promise((r) => { v.onloadeddata = r; setTimeout(r, 8000); });
}
document.getElementById('hoja')?.remove();
const hoja = document.createElement('div');
hoja.id = 'hoja';
hoja.style = `position:fixed;inset:0;z-index:2147483647;background:#000;display:grid;gap:3px;align-content:start;grid-template-columns:${DETALLE ? '1.9fr 1fr' : '1fr 1fr'}`;
document.body.append(hoja);
const ex = v.videoWidth / 1920;
const zonas = DETALLE ? [[880, 880, 900, 200, '100%'], [0, 840, 230, 240, '62%']] : [[0, 0, 1920, 1080, '100%']];
for (const s of SEGUNDOS) {
  await new Promise((r) => { v.onseeked = r; setTimeout(r, 4000); v.currentTime = s; });
  for (const [x, y, w, h, ancho] of zonas) {
    const c = document.createElement('canvas');
    const k = w > 1000 ? 0.5 : 1.6;
    c.width = w * k; c.height = h * k; c.style.width = ancho;
    const g = c.getContext('2d');
    g.drawImage(v, x * ex, y * ex, w * ex, h * ex, 0, 0, c.width, c.height);
    g.fillStyle = '#ff0'; g.font = 'bold 34px sans-serif'; g.fillText(`${s} s`, 8, 36);
    hoja.append(c);
  }
}
({ duracion: v.duration, cuadros: hoja.children.length });
