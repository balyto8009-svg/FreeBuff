/**
 * Check de CI del frontend (cero dependencias, Node puro).
 *
 * 1) EXTENSIONES CORRUPTAS: cualquier archivo bajo frontend/ (excluyendo
 *    node_modules y dist) con una extensión fuera de la lista permitida
 *    hace fallar el check — detecta restos de edición rota como .jsxas.
 *
 * 2) CSS/JS SIN REFERENCIAR: todo .js/.jsx/.css bajo src/ debe ser
 *    alcanzable por el grafo de imports empezando en index.html y
 *    src/main.jsx. Un módulo que nadie importa (código muerto) hace
 *    fallar el check.
 *
 * Uso: node frontend/scripts/check_frontend.mjs   (exit 0 = OK)
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const FRONTEND = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const SRC = path.join(FRONTEND, 'src');
const EXCLUDE_DIRS = new Set(['node_modules', 'dist']);

// Extensiones legítimas en un proyecto Vite/React. Cualquier otra
// (p. ej. ".jsxas") se considera corrupta y detiene la CI.
const ALLOWED_EXTENSIONS = new Set([
  // código
  'js', 'jsx', 'cjs', 'mjs', 'ts', 'tsx',
  // estilos
  'css', 'scss', 'sass', 'less',
  // marcado / datos
  'html', 'htm', 'json', 'xml', 'md', 'txt', 'yml', 'yaml', 'toml',
  // medios
  'svg', 'png', 'jpg', 'jpeg', 'gif', 'webp', 'avif', 'ico', 'bmp',
  // config/utilidades vistas en el repo
  'lock', 'example', 'bat', 'sh', 'ps1',
]);

// Sufijos de query de Vite (?raw, ?url…) que no forman parte de la extensión.
const stripQuery = (spec) => spec.split('?')[0];

const posix = (p) => p.split(path.sep).join('/');
const rel = (p) => posix(path.relative(FRONTEND, p));

const errors = [];

/** Recorre frontend/ devolviendo rutas de archivos, sin node_modules ni dist. */
function walk(dir, out = []) {
  let entries;
  try {
    entries = fs.readdirSync(dir, { withFileTypes: true });
  } catch {
    return out;
  }
  for (const e of entries) {
    const full = path.join(dir, e.name);
    if (e.isDirectory()) {
      if (EXCLUDE_DIRS.has(e.name)) continue;
      walk(full, out);
    } else if (e.isFile()) {
      out.push(full);
    }
  }
  return out;
}

// ------------------------------------------------------------------
// 1) Extensiones corruptas
// ------------------------------------------------------------------
const allFiles = walk(FRONTEND);
const badExtensions = [];
for (const file of allFiles) {
  const base = path.basename(file);
  if (base.startsWith('.')) continue; // .gitignore, .env, .eslintrc.cjs…
  const ext = path.extname(base).slice(1).toLowerCase();
  if (ext && !ALLOWED_EXTENSIONS.has(ext)) badExtensions.push(rel(file));
}
if (badExtensions.length) {
  errors.push(
    'Extensión corrupta o desconocida (no permitida):\n' +
    badExtensions.map((f) => `    - ${f}`).join('\n') +
    '\n  Si es un tipo de archivo legítimo, añádelo a ALLOWED_EXTENSIONS',
  );
}

// ------------------------------------------------------------------
// 2) CSS/JS sin referenciar (alcanzabilidad desde index.html + main.jsx)
// ------------------------------------------------------------------
const MODULE_EXTS = ['', '.js', '.jsx', '.css'];
const INDEX_CANDIDATES = ['/index.js', '/index.jsx'];

function resolveSpec(spec, importerDir) {
  const clean = stripQuery(spec);
  let base;
  if (clean.startsWith('./') || clean.startsWith('../')) {
    base = path.resolve(importerDir, clean);
  } else if (clean.startsWith('/')) {
    // Rutas absolutas: Vite las resuelve primero desde public/ (sirve esa
    // carpeta en la raíz) y después desde la raíz del proyecto.
    const desdePublic = path.join(FRONTEND, 'public', clean.slice(1));
    if (fs.existsSync(desdePublic) && fs.statSync(desdePublic).isFile()) {
      return desdePublic;
    }
    base = path.join(FRONTEND, clean.slice(1)); // /src/main.jsx desde index.html
  } else {
    return null; // paquete de npm (react, leaflet/…) — fuera del alcance
  }
  for (const ext of MODULE_EXTS) {
    const cand = base + ext;
    if (fs.existsSync(cand) && fs.statSync(cand).isFile()) return cand;
  }
  for (const suffix of INDEX_CANDIDATES) {
    const cand = base + suffix;
    if (fs.existsSync(cand) && fs.statSync(cand).isFile()) return cand;
  }
  return null;
}

/** Extrae los specs (ruta) que un archivo importa/exporta. */
function extractImports(file, content) {
  const specs = [];
  const fromRe = /(?:import|export)\s[^'";]*?\sfrom\s*['"]([^'"]+)['"]/g;
  const sideEffectRe = /import\s*['"]([^'"]+)['"]/g;
  const dynamicRe = /import\s*\(\s*['"]([^'"]+)['"]\s*\)/g;
  let m;
  while ((m = fromRe.exec(content))) specs.push(m[1]);
  while ((m = sideEffectRe.exec(content))) specs.push(m[1]);
  while ((m = dynamicRe.exec(content))) specs.push(m[1]);
  // Imports dinámicos no literales (template literals) son invisibles para
  // este check: se falla en lugar de arriesgar un falso "sin referenciar".
  if (/(?:^|[^.\w])import\s*\(\s*[`$]/.test(content)) {
    errors.push(
      `${rel(file)}: import() dinámico no literal — el check de referencias ` +
      'no puede resolverlo; usa un string literal.',
    );
  }
  return specs;
}

const visited = new Set();

function visit(file) {
  const key = posix(file);
  if (visited.has(key)) return;
  visited.add(key);
  const ext = path.extname(file).toLowerCase();
  if (ext !== '.js' && ext !== '.jsx' && ext !== '.mjs' && ext !== '.cjs') return;
  const content = fs.readFileSync(file, 'utf8');
  const dir = path.dirname(file);
  for (const spec of extractImports(file, content)) {
    const target = resolveSpec(spec, dir);
    if (target) visit(target);
    else if (spec.startsWith('.') || spec.startsWith('/')) {
      errors.push(`${rel(file)}: importa '${spec}' pero no resuelve a ningún archivo`);
    }
  }
}

// Raíces: index.html (src/href locales) + src/main.jsx
const htmlPath = path.join(FRONTEND, 'index.html');
if (fs.existsSync(htmlPath)) {
  const html = fs.readFileSync(htmlPath, 'utf8');
  for (const m of html.matchAll(/(?:src|href)\s*=\s*["']([^"']+)["']/g)) {
    const spec = m[1];
    if (/^(https?:|data:|mailto:|#)/.test(spec)) continue;
    const target = resolveSpec(spec, FRONTEND);
    if (target) visit(target);
    else errors.push(`index.html: referencia '${spec}' pero no resuelve a ningún archivo`);
  }
}
const mainPath = path.join(SRC, 'main.jsx');
if (fs.existsSync(mainPath)) visit(mainPath);

// Candidatos obligatorios: todo js/jsx/css de src/
const candidates = allFiles.filter((f) => {
  const e = path.extname(f).toLowerCase();
  return (e === '.js' || e === '.jsx' || e === '.css') && f.startsWith(SRC + path.sep);
});
const orphaned = candidates
  .filter((f) => !visited.has(posix(f)))
  .map(rel);
if (orphaned.length) {
  errors.push(
    'CSS/JS sin referenciar (nadie los importa desde index.html):\n' +
    orphaned.map((f) => `    - ${f}`).join('\n'),
  );
}

// ------------------------------------------------------------------
if (errors.length) {
  console.error('✗ check_frontend falló:\n');
  for (const e of errors) console.error(`  • ${e}\n`);
  process.exit(1);
}
console.log(`✓ check_frontend OK — ${allFiles.length} archivos revisados, ` +
  `${candidates.length} módulos src/ todos referenciados.`);
