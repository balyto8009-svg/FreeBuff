/**
 * Check de sintaxis del frontend — falla RÁPIDO antes de arrancar el dev server.
 *
 * 1) PARSED: transforma cada .js/.jsx de src/ (y vite.config.js) con esbuild,
 *    el mismo parser que usa Vite. Cualquier error de sintaxis o JSX roto
 *    detiene el proceso con exit 1 y la ruta + línea exactos.
 *
 * 2) CR SOLITARIO: bytes \r que no van seguidos de \n (residuos de edición
 *    rota tipo `>\r\n` dentro de JSX) también fallan el check — es la clase
 *    de daño que produjo el error «Expected identifier but found "/"».
 *
 * Uso: node scripts/syntax_check.mjs   (exit 0 = OK)
 * Se ejecuta automáticamente en `npm run dev` (vite no arranca si falla).
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { transform } from 'esbuild';

const FRONTEND = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const SRC = path.join(FRONTEND, 'src');
const EXCLUDE_DIRS = new Set(['node_modules', 'dist']);
const EXTRA_FILES = ['vite.config.js']; // entradas fuera de src/

const errors = [];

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

const rel = (p) => path.relative(FRONTEND, p).split(path.sep).join('/');

// ------------------------------------------------------------------
// 1) CR solitario en cualquier archivo de texto del proyecto (excl. binarios)
// ------------------------------------------------------------------
const TEXT_EXT = /\.(jsx?|mjs|cjs|css|html?|json|md|txt|svg|ya?ml)$/i;
const allFiles = walk(FRONTEND);
for (const file of allFiles) {
  const buf = fs.readFileSync(file);
  let lone = false;
  for (let i = 0; i < buf.length; i++) {
    if (buf[i] === 0x0d && buf[i + 1] !== 0x0a) {
      lone = true;
      break;
    }
  }
  if (lone && TEXT_EXT.test(file)) {
    errors.push(
      `${rel(file)}: bytes CR solitario (\\r sin \\n) — residuo de edición ` +
      'rota; normaliza el archivo a LF.',
    );
  }
}

// ------------------------------------------------------------------
// 2) Sintaxis con esbuild (el parser real de Vite)
// ------------------------------------------------------------------
const jsFiles = [
  ...walk(SRC).filter((f) => /\.(jsx?|mjs|cjs)$/i.test(f)),
  ...EXTRA_FILES
    .map((f) => path.join(FRONTEND, f))
    .filter((f) => fs.existsSync(f)),
];

for (const file of jsFiles) {
  const source = fs.readFileSync(file, 'utf8');
  try {
    await transform(source, {
      loader: file.endsWith('x') ? 'jsx' : 'js',
      sourcefile: rel(file),
    });
  } catch (e) {
    // e.message trae "Transform failed with N errors:" + bloques
    // "ERROR: <detalle>\n<snippet>\n^" — conservamos el detalle útil.
    const loc = e.errors?.[0]?.location;
    const where = loc
      ? `${rel(file)}:${loc.line}:${loc.column}`
      : rel(file);
    const lines = String(e.message).split('\n');
    const errIdx = lines.findIndex((l) => l.includes('ERROR:'));
    const detail = (errIdx >= 0 ? lines.slice(errIdx) : [lines[0]])
      .join('\n')
      .replace(/\n\s*$/g, '');
    errors.push(`${where}:\n      ${detail.split('\n').join('\n      ')}`);
  }
}

// ------------------------------------------------------------------
if (errors.length) {
  console.error('✗ syntax_check falló:\n');
  for (const e of errors) console.error(`  • ${e}\n`);
  console.error('  El dev server NO arranca hasta corregir estos archivos.');
  process.exit(1);
}
console.log(`✓ syntax_check OK — ${jsFiles.length} archivos JS/JSX parsean, ` +
  'sin CR solitarios.');
