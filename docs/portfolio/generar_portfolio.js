// Portfolio técnico-estratégico — Fase III (pptxgenjs)
const pptxgen = require("pptxgenjs");
const path = require("path");
const fs = require("fs");

const REPO = "/Users/manu/Documents/faseIII";
const D = (p) => path.join(REPO, p);
const SALIDA = process.argv[2] || D("docs/entregables/3_Portfolio_Tecnico_Estrategico.pptx");

const THEME = {
  name: "Fraude MLOps",
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "0B1F3A", lt1: "FFFFFF", dk2: "334155", lt2: "EEF2F7",
    accent1: "0E7C86", accent2: "E4572E", accent3: "F2A541", accent4: "3B5BA5",
    accent5: "6B7A90", accent6: "2E9E5B", hlink: "0E7C86", folHlink: "3B5BA5",
  },
};
const HEX = THEME.colors;

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5
pres.author = "Manuel de Jesus Ramiro Velázquez Tapia";
pres.title = "Portfolio técnico-estratégico — Detección de fraude con MLOps y GitOps";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const C = pres.SchemeColor;

const W = 13.333, M = 0.6;

// ---------- Layouts ----------
pres.defineSlideMaster({
  title: "PORTADA",
  background: { color: C.text1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: M, y: 1.7, w: 9.6, h: 2.5, fontSize: 40, bold: true, color: C.background1, valign: "top", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: M, y: 4.35, w: 9.6, h: 1.0, fontSize: 18, color: "CADBEA", valign: "top", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENIDO",
  background: { color: C.background1 },
  margin: [0.5, 0.6, 0.6, 0.6],
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: M, y: 0.28, w: W - 2 * M, h: 1.05, fontSize: 28, bold: true, color: C.text1, valign: "middle", margin: 0 }, text: "" } },
    { text: { text: "Fase III · Detección de fraude con MLOps y GitOps · AL07183522", options: { x: M, y: 7.0, w: 9, h: 0.3, fontSize: 10, color: C.accent5, margin: 0 } } },
  ],
  slideNumber: { x: W - M - 0.6, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: HEX.accent5, align: "right" },
});
pres.defineSlideMaster({
  title: "CIERRE",
  background: { color: C.text1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: M, y: 0.5, w: W - 2 * M, h: 0.9, fontSize: 34, bold: true, color: C.background1, valign: "middle", margin: 0 }, text: "" } },
  ],
});

// ---------- Helpers ----------
let n = 0;
const nombre = (s) => `${s}-${++n}`;
function txt(slide, text, o) {
  slide.addText(text, { isTextBox: true, margin: 0, fontSize: 14, color: C.text2, valign: "top", objectName: nombre("texto"), ...o });
}
function tarjeta(slide, x, y, w, h, fill = C.background2) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.12, fill: { color: fill }, line: { color: fill }, objectName: nombre("tarjeta") });
}
function circulo(slide, x, y, d, color, etiqueta) {
  slide.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color }, line: { color }, objectName: nombre("circulo") });
  txt(slide, etiqueta, { x, y, w: d, h: d, align: "center", valign: "middle", fontSize: 16, bold: true, color: C.background1 });
}
function cifra(slide, x, y, w, valor, etiqueta, color = C.accent1) {
  txt(slide, valor, { x, y, w, h: 0.95, fontSize: 48, bold: true, color, fontFace: THEME.headFontFace });
  txt(slide, etiqueta, { x, y: y + 1.0, w, h: 0.8, fontSize: 14, color: C.text2 });
}
function imagen(slide, archivo, x, y, w, h, sombra = true) {
  const o = { path: D(archivo), x, y, w, h, objectName: nombre("imagen"), altText: path.basename(archivo) };
  if (sombra) o.shadow = { type: "outer", color: "94A3B8", opacity: 0.35, blur: 6, offset: 2, angle: 90 };
  slide.addImage(o);
}
function tamanoImagen(archivo, maxW, maxH) {
  // lee dimensiones PNG
  const b = fs.readFileSync(D(archivo));
  const w = b.readUInt32BE(16), h = b.readUInt32BE(20);
  const r = Math.min(maxW / w, maxH / h);
  return { w: w * r, h: h * r };
}
function contenido(seccion, titulo) {
  const s = pres.addSlide({ masterName: "CONTENIDO", sectionTitle: seccion });
  s.addText(titulo, { placeholder: "title" });
  return s;
}

// ================= 1. Portada =================
pres.addSection({ title: "Introducción" });
let s = pres.addSlide({ masterName: "PORTADA", sectionTitle: "Introducción" });
s.addText("Detección de fraude en producción: de un modelo a un sistema MLOps/GitOps", { placeholder: "title" });
s.addText("Portfolio técnico-estratégico · Fase III — Gestión de proyectos de inteligencia artificial", { placeholder: "body" });
txt(s, [
  { text: "Manuel de Jesus Ramiro Velázquez Tapia", options: { bold: true, breakLine: true } },
  { text: "Matrícula AL07183522 · Docente: Luis Ariel Vazquez Piña · 29 de noviembre de 2026", options: { breakLine: true } },
  { text: "github.com/AL07183522/faseIII", options: { color: C.accent3 } },
], { x: M, y: 5.6, w: 9, h: 1.1, fontSize: 14, color: "CADBEA" });
circulo(s, 10.6, 1.9, 2.1, C.accent2, "");
txt(s, [{ text: "−23 %", options: { breakLine: true, fontSize: 40, bold: true } }, { text: "costo por errores", options: { fontSize: 13 } }],
  { x: 10.6, y: 1.9, w: 2.1, h: 2.1, align: "center", valign: "middle", color: C.background1, fontFace: THEME.headFontFace });
circulo(s, 10.95, 4.25, 1.55, C.accent1, "");
txt(s, [{ text: "−37 %", options: { breakLine: true, fontSize: 28, bold: true } }, { text: "falsas alarmas", options: { fontSize: 11 } }],
  { x: 10.95, y: 4.25, w: 1.55, h: 1.55, align: "center", valign: "middle", color: C.background1, fontFace: THEME.headFontFace });
s.addNotes("Presentación del proyecto. Mensaje central: el valor no está solo en el modelo, sino en el sistema que lo mantiene confiable en producción.");

// ================= 2. Problema de negocio =================
s = contenido("Introducción", "El problema: cada fraude no detectado cuesta 60 veces más que una falsa alarma");
cifra(s, M, 1.55, 3.6, "$1,500", "USD por fraude no detectado (falso negativo): pérdida directa, contracargo y atención", C.accent2);
cifra(s, M + 4.1, 1.55, 3.6, "$25", "USD por falsa alarma (falso positivo): fricción, llamada y riesgo de abandono", C.accent4);
cifra(s, M + 8.2, 1.55, 3.6, "12.4 %", "de transacciones fraudulentas en el dataset (2,500 transacciones, 12 variables)", C.accent1);
tarjeta(s, M, 4.0, W - 2 * M, 2.7);
txt(s, "Por qué un modelo en un notebook no basta", { x: M + 0.35, y: 4.2, w: 6, h: 0.4, fontSize: 18, bold: true, color: C.text1, fontFace: THEME.headFontFace });
txt(s, [
  { text: "La fase II entregó un Random Forest útil (recall 95.7 %), pero se entrenaba dentro del build, sin versión, sin criterio de aceptación ni despliegue automatizado.", options: { bullet: true, breakLine: true } },
  { text: "Los patrones de fraude cambian: sin monitoreo, el modelo se degrada en silencio y el primer síntoma es la queja del cliente.", options: { bullet: true, breakLine: true } },
  { text: "Un banco necesita poder responder: ¿qué modelo tomó esta decisión, con qué datos y quién lo aprobó?", options: { bullet: true } },
], { x: M + 0.35, y: 4.75, w: W - 2 * M - 0.7, h: 1.8, fontSize: 15, paraSpaceAfter: 6 });
s.addNotes("Problema de negocio: costos asimétricos. La pregunta de negocio no es la exactitud, es cuánto dinero se pierde por errores y cuánta fricción se genera.");

// ================= 3. Resultados =================
s = contenido("Introducción", "Resultado: un modelo mejor y un sistema que lo mantiene confiable");
const res = [
  ["−23 %", "costo de errores en prueba ($16,275 → $12,500)", C.accent2],
  ["−37 %", "falsas alarmas (411 → 260) con los mismos 4 fraudes no detectados", C.accent1],
  ["70", "pruebas automatizadas: datos, pipeline, modelo, API e integración", C.accent4],
  ["90 s", "para detectar un cambio de población (≈ 380 transacciones; PSI máx. 0.675)", C.accent3],
];
res.forEach(([v, e, col], i) => {
  const x = M + i * 3.1;
  tarjeta(s, x, 1.5, 2.85, 2.6);
  txt(s, v, { x: x + 0.25, y: 1.7, w: 2.4, h: 0.9, fontSize: 40, bold: true, color: col, fontFace: THEME.headFontFace });
  txt(s, e, { x: x + 0.25, y: 2.65, w: 2.4, h: 1.3, fontSize: 14 });
});
txt(s, "Qué se construyó", { x: M, y: 4.45, w: 6, h: 0.4, fontSize: 18, bold: true, color: C.text1, fontFace: THEME.headFontFace });
txt(s, [
  { text: "Pipeline CI/CD de 5 etapas con quality gate campeón vs. retador", options: { bullet: true, breakLine: true } },
  { text: "Versionado de modelos con linaje (commit, datos, parámetros, artefacto)", options: { bullet: true, breakLine: true } },
  { text: "Despliegue GitOps con Argo CD verificado en Kubernetes", options: { bullet: true } },
], { x: M, y: 4.95, w: 5.9, h: 1.7, fontSize: 15, paraSpaceAfter: 6 });
txt(s, [
  { text: "Monitoreo con Prometheus/Grafana y detección de deriva", options: { bullet: true, breakLine: true } },
  { text: "Auditoría de cada decisión con bitácora encadenada SHA-256", options: { bullet: true, breakLine: true } },
  { text: "Optimización basada en 43 experimentos registrados en MLflow", options: { bullet: true } },
], { x: M + 6.3, y: 4.95, w: 5.9, h: 1.7, fontSize: 15, paraSpaceAfter: 6 });
s.addNotes("Resumen ejecutivo en cuatro cifras. Las cifras de costo se miden sobre el mismo conjunto de prueba que la fase II, por lo que la comparación es directa.");

// ================= 4. Arquitectura =================
pres.addSection({ title: "Solución técnica" });
s = contenido("Solución técnica", "Arquitectura: servicio, monitoreo y auditoría en un mismo ciclo");
let t = tamanoImagen("docs/diagramas/arquitectura.png", W - 2 * M, 5.5);
imagen(s, "docs/diagramas/arquitectura.png", (W - t.w) / 2, 1.35, t.w, t.h, false);
s.addNotes("Recorrido: canal digital, nginx, API con modelo v2.0.0. La API publica métricas, calcula deriva en línea y escribe una bitácora auditada. Abajo, los procesos por lotes cierran el ciclo de mejora continua.");

// ================= 5. Pipeline =================
s = contenido("Solución técnica", "Pipeline: ningún modelo llega a producción sin pasar cinco filtros automáticos");
t = tamanoImagen("docs/diagramas/pipeline.png", W - 2 * M, 5.5);
imagen(s, "docs/diagramas/pipeline.png", (W - t.w) / 2, 1.35, t.w, t.h, false);
s.addNotes("GitHub Actions: calidad, entrenamiento con quality gate, contenedores e integración, publicación en GHCR con etiqueta inmutable y despliegue GitOps verificado con Argo CD en kind.");

// ================= 6. Optimización (gráficas nativas) =================
s = contenido("Solución técnica", "Optimización con evidencia: menos sobreajuste, menos costo, mismo recall");
const ejes = { catAxisLabelColor: HEX.dk2, valAxisLabelColor: HEX.dk2, catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt",
  catAxisLabelFontSize: 12, valAxisLabelFontSize: 11, valGridLine: { color: "D7DEE8", size: 0.5 }, catGridLine: { style: "none" },
  showLegend: false, showValue: true, dataLabelPosition: "outEnd", dataLabelColor: HEX.dk1, dataLabelFontSize: 13, dataLabelFontFace: "+mn-lt",
  titleColor: HEX.dk1, titleFontSize: 15, titleFontFace: "+mn-lt", showTitle: true };
s.addChart(pres.charts.BAR, [{ name: "Costo USD", labels: ["v1.0.0 (fase II)", "v2.0.0"], values: [16275, 12500] }],
  { x: M, y: 1.4, w: 4.0, h: 3.6, barDir: "col", chartColors: [HEX.accent5, HEX.accent1], title: "Costo de errores en prueba (USD)",
    dataLabelFormatCode: "$#,##0", valAxisLabelFormatCode: "$#,##0", valAxisMinVal: 0, objectName: "grafica-costo", ...ejes });
s.addChart(pres.charts.BAR, [{ name: "Falsas alarmas", labels: ["v1.0.0 (fase II)", "v2.0.0"], values: [411, 260] }],
  { x: M + 4.2, y: 1.4, w: 4.0, h: 3.6, barDir: "col", chartColors: [HEX.accent5, HEX.accent1], title: "Falsas alarmas en prueba",
    valAxisMinVal: 0, objectName: "grafica-fp", ...ejes });
tarjeta(s, M + 8.55, 1.4, 3.6, 5.3);
txt(s, "Cómo se eligió v2.0.0", { x: M + 8.85, y: 1.6, w: 3.1, h: 0.4, fontSize: 17, bold: true, color: C.text1, fontFace: THEME.headFontFace });
txt(s, [
  { text: "43 configuraciones (RF, Gradient Boosting, regresión logística) en MLflow", options: { bullet: true, breakLine: true } },
  { text: "Evaluadas solo con validación cruzada del entrenamiento", options: { bullet: true, breakLine: true } },
  { text: "RF profundidad 10, 300 árboles, sin 2 variables poco informativas", options: { bullet: true, breakLine: true } },
  { text: "Brecha de sobreajuste 0.073 → 0.064; PR-AUC 0.769 → 0.808", options: { bullet: true, breakLine: true } },
  { text: "Inferencia con n_jobs=1: 14.3 → 4.2 ms", options: { bullet: true } },
], { x: M + 8.85, y: 2.15, w: 3.1, h: 4.4, fontSize: 14, paraSpaceAfter: 8 });
txt(s, "Mismos 4 fraudes no detectados de 93: la mejora viene de dejar de molestar a clientes legítimos (tasa de falsas alarmas 63 % → 40 %).",
  { x: M, y: 5.35, w: 8.2, h: 1.0, fontSize: 15, italic: true, color: C.text1 });
s.addNotes("La regla de selección fue costo mínimo con sobreajuste controlado. Un dato importante: con el límite de 0.06 solo pasaba la regresión logística, el peor modelo; por eso el límite se recalibró a 0.07 con evidencia.");

// ================= 7. Quality gate y versionado =================
s = contenido("Solución técnica", "Quality gate y versionado: cada versión es comparable, trazable y reversible");
const fila = (c) => c.map((v) => ({ text: String(v), options: { fontSize: 13, color: HEX.dk2 } }));
const cab = (c) => c.map((v) => ({ text: v, options: { bold: true, fontSize: 13, color: "FFFFFF", fill: { color: HEX.dk1 } } }));
s.addTable([
  cab(["Regla del gate", "Límite", "v2.0.0"]),
  fila(["PR-AUC mínimo", "≥ 0.70", "0.8075 ✓"]),
  fila(["Recall (umbral de costo)", "≥ 0.90", "0.957 ✓"]),
  fila(["Brecha de sobreajuste", "≤ 0.07", "0.0642 ✓"]),
  fila(["Latencia p95 de inferencia", "≤ 50 ms", "8.7 ms ✓"]),
  fila(["Costo vs. campeón v1.0.0", "≤ $17,089", "$12,500 ✓"]),
  fila(["PR-AUC vs. campeón", "≥ 0.7486", "0.8075 ✓"]),
  fila(["Reproducibilidad en CI", "|Δ| ≤ 0.01", "verificada ✓"]),
], { x: M, y: 1.45, w: 6.4, colW: [3.2, 1.5, 1.7], border: { type: "solid", pt: 0.5, color: "D7DEE8" }, rowH: 0.42, fontFace: "Calibri", objectName: "tabla-gate" });
const versiones = [
  ["Git", "código, params.yaml y registro de modelos"],
  ["Linaje", "commit · SHA-256 de datos, parámetros y artefacto"],
  ["GHCR", "imágenes inmutables 2.0.0-<sha>"],
  ["Releases", "artefacto extraído de la imagen promovida"],
  ["MLflow", "43 experimentos de optimización"],
];
versiones.forEach(([k, v], i) => {
  const y = 1.45 + i * 1.0;
  circulo(s, M + 6.9, y + 0.05, 0.7, [C.accent1, C.accent4, C.accent2, C.accent3, C.accent6][i], String(i + 1));
  txt(s, k, { x: M + 7.8, y, w: 4.3, h: 0.4, fontSize: 16, bold: true, color: C.text1 });
  txt(s, v, { x: M + 7.8, y: y + 0.4, w: 4.3, h: 0.45, fontSize: 14 });
});
s.addNotes("El modelo de la fase II no cumple la nueva brecha de sobreajuste: se registró como línea base con una excepción auditada en vez de relajar la regla. Eso también es gobierno de modelos.");

// ================= 8. GitOps =================
s = contenido("Solución técnica", "Despliegue GitOps: Git es la única fuente de verdad del clúster");
t = tamanoImagen("docs/diagramas/gitops.png", W - 2 * M, 3.4);
imagen(s, "docs/diagramas/gitops.png", (W - t.w) / 2, 1.3, t.w, t.h, false);
const gitops = [
  ["Sin credenciales en la CI", "Argo CD jala los cambios; la CI solo hace un commit"],
  ["Rollback en segundos", "git revert del commit GitOps"],
  ["Self-heal comprobado", "frontend escalado a 0 → Argo CD lo restaura"],
];
gitops.forEach(([k, v], i) => {
  const x = M + i * 4.1;
  tarjeta(s, x, 5.15, 3.85, 1.55);
  txt(s, k, { x: x + 0.25, y: 5.3, w: 3.4, h: 0.4, fontSize: 16, bold: true, color: C.accent1 });
  txt(s, v, { x: x + 0.25, y: 5.75, w: 3.4, h: 0.8, fontSize: 14 });
});
s.addNotes("Staging se actualiza automáticamente; producción requiere el workflow de promoción, que copia la misma etiqueta: nunca se reconstruye lo que se promueve.");

// ================= 9. Monitoreo =================
pres.addSection({ title: "Operación y evidencias" });
s = contenido("Operación y evidencias", "Monitoreo: la deriva se detectó en 90 segundos y sin falsos positivos");
t = tamanoImagen("docs/evidencias/grafana_dashboard_deriva.png", 7.4, 5.4);
imagen(s, "docs/evidencias/grafana_dashboard_deriva.png", M, 1.35, t.w, t.h);
const xm = M + t.w + 0.45, wm = W - M - xm;
cifra(s, xm, 1.35, wm, "0.675", "PSI máximo con el cambio de población (alerta ≥ 0.25); 0.018 con tráfico normal", C.accent2);
cifra(s, xm, 3.3, wm, "3 de 3", "variables alteradas detectadas; las 7 no alteradas siguieron estables (PSI ≤ 0.026)", C.accent1);
txt(s, "Impacto de negocio visible antes que las etiquetas: las retenciones con autenticación reforzada pasaron de 31 % a 55 %.",
  { x: xm, y: 5.25, w: wm, h: 1.3, fontSize: 14, italic: true, color: C.text1 });
s.addNotes("Simulación de 8.5 minutos: 1,200 transacciones normales y 900 con un cambio de población. Prometheus disparó DerivaDeDatosCritica y DerivaDePrediccion; el workflow programado convierte la alerta en una incidencia de reentrenamiento.");

// ================= 10. Auditoría =================
s = contenido("Operación y evidencias", "Auditoría: cada decisión se puede rastrear y cualquier alteración se detecta");
tarjeta(s, M, 1.4, 6.0, 5.3, HEX.dk1);
txt(s, "Verificación de la bitácora", { x: M + 0.35, y: 1.6, w: 5.4, h: 0.4, fontSize: 16, bold: true, color: C.background1 });
txt(s, [
  { text: "registros: 2,062 · integridad: ok", options: { breakLine: true } },
  { text: "modelo 2.0.0 · artefacto ebecc87a3efc", options: { breakLine: true } },
  { text: " ", options: { breakLine: true } },
  { text: "Registro 501 alterado →", options: { breakLine: true, color: "F2A541" } },
  { text: "«el contenido no coincide con su hash»", options: { breakLine: true } },
  { text: " ", options: { breakLine: true } },
  { text: "Registro 1000 borrado →", options: { breakLine: true, color: "F2A541" } },
  { text: "«el hash anterior no coincide»", options: {} },
], { x: M + 0.35, y: 2.15, w: 5.4, h: 4.3, fontSize: 15, color: "E2E8F0", fontFace: "Courier New" });
const aud = [
  ["¿Qué modelo decidió?", "versión y hash del artefacto en cada respuesta y registro"],
  ["¿Se alteró algo?", "cadena SHA-256 y verificador independiente"],
  ["¿Quién lo aprobó?", "gate por versión, PR, environment de producción"],
  ["¿Qué estaba desplegado?", "commits gitops(staging/produccion)"],
];
aud.forEach(([k, v], i) => {
  const y = 1.45 + i * 1.32;
  txt(s, k, { x: M + 6.5, y, w: 5.6, h: 0.42, fontSize: 17, bold: true, color: C.text1, fontFace: THEME.headFontFace });
  txt(s, v, { x: M + 6.5, y: y + 0.45, w: 5.6, h: 0.7, fontSize: 14 });
});
s.addNotes("En un banco la auditoría es un requisito regulatorio. La bitácora es append-only y encadenada; en producción se enviaría a almacenamiento inmutable.");

// ================= 11. Evidencias =================
s = contenido("Operación y evidencias", "Evidencias del proceso: pipeline, experimentos, aplicación y alertas");
const ev = [
  ["docs/evidencias/actions_ci_cd.png", "GitHub Actions: 5 etapas en verde"],
  ["docs/evidencias/mlflow_experimentos.png", "MLflow: 43 ejecuciones"],
  ["docs/evidencias/app_frontend_v2.png", "Aplicación con modelo v2.0.0"],
  ["docs/evidencias/prometheus_alertas.png", "Prometheus: alertas de deriva"],
];
ev.forEach(([f, cap], i) => {
  const x = M + (i % 2) * 6.15, y = 1.35 + Math.floor(i / 2) * 2.85;
  const bw = 5.9, bh = 2.3;
  t = tamanoImagen(f, bw, bh);
  imagen(s, f, x + (bw - t.w) / 2, y, t.w, t.h);
  txt(s, cap, { x, y: y + 2.35, w: bw, h: 0.35, fontSize: 12, color: C.accent5, align: "center" });
});
s.addNotes("Todas las evidencias están en docs/evidencias y en las ejecuciones públicas de GitHub Actions del repositorio.");

// ================= 12. Stack =================
s = contenido("Operación y evidencias", "Stack tecnológico: herramientas estándar de la industria, versiones fijadas");
const stack = [
  ["Modelado", "Python 3.14 · scikit-learn 1.9 · pandas · MLflow 3.18", C.accent1],
  ["Servicio", "FastAPI · Uvicorn · Pydantic · nginx 1.27", C.accent4],
  ["Calidad", "pytest · ruff · contrato de datos · quality gate", C.accent6],
  ["CI/CD", "GitHub Actions · Docker · GHCR · Releases", C.accent2],
  ["GitOps", "Kubernetes · Kustomize · Argo CD 3.6 · kind", C.accent3],
  ["Observabilidad", "Prometheus 3.16 · Grafana 13 · PSI · bitácora SHA-256", C.accent5],
];
stack.forEach(([k, v, col], i) => {
  const x = M + (i % 3) * 4.1, y = 1.5 + Math.floor(i / 3) * 2.6;
  tarjeta(s, x, y, 3.85, 2.25);
  circulo(s, x + 0.3, y + 0.3, 0.6, col, String(i + 1));
  txt(s, k, { x: x + 1.1, y: y + 0.38, w: 2.6, h: 0.45, fontSize: 18, bold: true, color: C.text1, fontFace: THEME.headFontFace });
  txt(s, v, { x: x + 0.3, y: y + 1.1, w: 3.3, h: 1.0, fontSize: 14 });
});
s.addNotes("Elección deliberada de herramientas abiertas y estándar: lo que se demuestra aquí se traslada a cualquier banco o nube.");

// ================= 13. Valor estratégico =================
pres.addSection({ title: "Impacto y cierre" });
s = contenido("Impacto y cierre", "Valor estratégico: menos pérdidas, menos fricción y menor riesgo operativo");
const valor = [
  ["Financiero", "Costo de errores por cada 1,000 transacciones: $21,700 → $16,667 (−23 %)."],
  ["Cliente", "Legítimas con fricción por cada 1,000: 626 → 396. Menos llamadas y menos abandono."],
  ["Velocidad", "Un cambio de modelo pasa de PR a staging sin pasos manuales, con rollback inmediato."],
  ["Riesgo y cumplimiento", "Linaje, gate y bitácora verificable responden a auditoría y gestión de riesgo de modelos."],
];
valor.forEach(([k, v], i) => {
  const y = 1.45 + i * 1.3;
  circulo(s, M, y, 0.8, [C.accent1, C.accent4, C.accent3, C.accent2][i], String(i + 1));
  txt(s, k, { x: M + 1.1, y: y - 0.02, w: 6.2, h: 0.42, fontSize: 18, bold: true, color: C.text1, fontFace: THEME.headFontFace });
  txt(s, v, { x: M + 1.1, y: y + 0.42, w: 6.2, h: 0.75, fontSize: 14 });
});
tarjeta(s, M + 7.7, 1.45, 4.45, 5.2);
txt(s, "Roles del proyecto", { x: M + 8.0, y: 1.65, w: 3.9, h: 0.4, fontSize: 17, bold: true, color: C.text1, fontFace: THEME.headFontFace });
txt(s, [
  { text: "Data scientist: ", options: { bold: true } }, { text: "métricas de costo, experimentos", options: { breakLine: true } },
  { text: "ML engineer: ", options: { bold: true } }, { text: "pipeline, API, contenedores", options: { breakLine: true } },
  { text: "Plataforma/SRE: ", options: { bold: true } }, { text: "GitOps, monitoreo, SLO", options: { breakLine: true } },
  { text: "Negocio: ", options: { bold: true } }, { text: "costos FN/FP, niveles de riesgo", options: { breakLine: true } },
  { text: "Riesgo/auditoría: ", options: { bold: true } }, { text: "linaje, bitácora, excepciones", options: {} },
], { x: M + 8.0, y: 2.2, w: 3.9, h: 3.0, fontSize: 14, paraSpaceAfter: 8 });
txt(s, "Lectura prudente: el dataset es sintético (12.4 % de fraude). La mejora relativa es el resultado robusto; las cifras absolutas se confirman con datos reales.",
  { x: M + 8.0, y: 5.25, w: 3.9, h: 1.3, fontSize: 12, italic: true, color: C.accent5 });
s.addNotes("Traducción a negocio. Se evita prometer ahorros absolutos con datos sintéticos; se comunica la mejora relativa y el plan para validarla.");

// ================= 14. Decisiones y aprendizajes =================
s = contenido("Impacto y cierre", "Decisiones basadas en datos, incluidas las que se descartaron");
const dec = [
  ["Recalibrar el gate", "Con brecha ≤ 0.06 solo pasaba el peor modelo (PR-AUC 0.28). Se fijó 0.07 con 43 experimentos como evidencia.", C.accent1],
  ["Descartar async", "Hipótesis: contención de hilos. Medido: p95 134 ms vs. 92 ms. Se revirtió y se escaló horizontalmente (HPA).", C.accent2],
  ["Imagen sin entrenamiento", "Lo que se prueba es exactamente lo que se despliega; la promoción no reconstruye.", C.accent4],
  ["Fallo útil de la CI", "La primera corrida detectó una dependencia oculta del verificador de auditoría antes de publicar nada.", C.accent3],
];
dec.forEach(([k, v, col], i) => {
  const x = M + (i % 2) * 6.15, y = 1.45 + Math.floor(i / 2) * 2.65;
  tarjeta(s, x, y, 5.9, 2.35);
  circulo(s, x + 0.3, y + 0.3, 0.6, col, String(i + 1));
  txt(s, k, { x: x + 1.1, y: y + 0.38, w: 4.5, h: 0.45, fontSize: 18, bold: true, color: C.text1, fontFace: THEME.headFontFace });
  txt(s, v, { x: x + 0.3, y: y + 1.1, w: 5.3, h: 1.1, fontSize: 14 });
});
s.addNotes("Muestra criterio profesional: formular hipótesis, medir y descartar lo que no funciona.");

// ================= 15. Cierre =================
s = pres.addSlide({ masterName: "CIERRE", sectionTitle: "Impacto y cierre" });
s.addText("Próximos pasos", { placeholder: "title" });
const pasos = [
  ["Piloto en sombra", "Correr v2.0.0 junto al sistema actual con datos reales etiquetados"],
  ["Despliegue canario", "Argo Rollouts con análisis automático de métricas"],
  ["Explicabilidad", "SHAP por decisión para la mesa de fraude"],
  ["Datos a escala", "DVC + almacenamiento remoto y registro de MLflow"],
];
pasos.forEach(([k, v], i) => {
  const x = M + i * 3.1;
  circulo(s, x, 1.9, 0.8, [C.accent1, C.accent3, C.accent2, C.accent4][i], String(i + 1));
  txt(s, k, { x, y: 2.95, w: 2.85, h: 0.45, fontSize: 18, bold: true, color: C.background1, fontFace: THEME.headFontFace });
  txt(s, v, { x, y: 3.45, w: 2.85, h: 1.2, fontSize: 14, color: "CADBEA" });
});
txt(s, [
  { text: "Repositorio: ", options: { bold: true } }, { text: "github.com/AL07183522/faseIII", options: { color: C.accent3, breakLine: true } },
  { text: "Documento explicativo del pipeline · Documento técnico de operación · Simulación de entrevista", options: {} },
], { x: M, y: 5.6, w: W - 2 * M, h: 0.9, fontSize: 15, color: "CADBEA" });
s.addNotes("Cierre: el sistema ya es operable; el siguiente paso de mayor valor es validar con datos reales en modo sombra.");

(async () => {
  await pres.writeFile({ fileName: SALIDA });
  const { applyTheme } = require(process.env.SKILL_DIR + "/scripts/apply_theme.js");
  await applyTheme(SALIDA, THEME);
  console.log("ok", SALIDA);
})();
