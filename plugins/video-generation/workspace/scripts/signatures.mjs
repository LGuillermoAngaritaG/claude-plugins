// Read TypeScript declarations without evaluating project code. These are
// navigation hints for an editor. The compiler remains the authority.
import {existsSync, readFileSync, realpathSync} from 'node:fs';
import {createRequire} from 'node:module';
import {dirname, relative, resolve, sep} from 'node:path';

const parse = createRequire(import.meta.url)('@babel/parser').parse;
const {names, selections, fallback, kit} = JSON.parse(readFileSync(0, 'utf8'));
const catalogue = names.length === 1 && names[0] === 'kit';
const root = resolve('src') + sep;
const files = new Map();
const type = (node) => ['TSTypeAliasDeclaration', 'TSInterfaceDeclaration'].includes(node?.type);

const load = (path) => {
  if (files.has(path)) return files.get(path);
  if (!path.startsWith(root) || !/\.tsx?$/.test(path) || !existsSync(path) || !realpathSync(path).startsWith(root)) return;
  const source = readFileSync(path, 'utf8');
  const {program, tokens} = parse(source, {sourceType: 'module', plugins: ['typescript', 'jsx'], tokens: true});
  const defs = new Map(), imports = new Map();
  for (const row of program.body) {
    if (row.type === 'ImportDeclaration' && row.source.value.startsWith('.')) {
      const base = resolve(dirname(path), row.source.value);
      for (const s of row.specifiers) {
        if (s.type === 'ImportSpecifier') imports.set(s.local.name, {base, name: s.imported.name});
      }
    }
    const exported = row.type === 'ExportNamedDeclaration';
    const decl = exported ? row.declaration : row;
    for (const node of decl?.declarations ?? [decl]) {
      if (node?.id?.name) defs.set(node.id.name, {node, exported});
    }
  }
  const file = {path, source, defs, imports, program, tokens};
  files.set(path, file);
  return file;
};

const target = (file, local) => {
  const ref = file.imports.get(local);
  if (!ref) return {file, name: local};
  for (const suffix of ['.tsx', '.ts', '/index.tsx', '/index.ts']) {
    const dependency = load(ref.base + suffix);
    if (dependency?.defs.get(ref.name)?.exported) return {file: dependency, name: ref.name};
  }
  return {};
};

// Strip comments and redundant spacing between tokens only. Whitespace
// inside a literal or a template can be significant to the caller.
const declaration = ({tokens, source}, start, end) => {
  let text = '', last = start;
  for (const token of tokens) {
    if (token.start >= end) break;
    if (token.start < start || token.type === 'CommentLine' || token.type === 'CommentBlock') continue;
    const value = source.slice(token.start, token.end);
    const tight = catalogue && (/[;:{(,=|&]$/.test(text) || /^[;:})=|&]/.test(value));
    if (text && token.start > last && !tight) text += ' ';
    text += value;
    last = token.end;
  }
  return text.replace(/\s*=>[\s(]*$/, '');
};

const shown = new Set();
const show = (file, name, local, related = true) => {
  const node = file?.defs.get(name)?.node;
  if (!node) return false;
  if (shown.has(node)) return true;
  shown.add(node);
  // Include destructured parameters, optional props and return types, never
  // the implementation or a large data literal.
  const {path} = file;
  const fn = node.init ?? node;
  const value = catalogue && ['StringLiteral', 'NumericLiteral', 'BooleanLiteral'].includes(fn.type) && fn.end - fn.start <= 64;
  const end = type(node) || value ? node.end : node.id.typeAnnotation?.end ?? fn.body?.start ?? node.id.end;
  const signature = declaration(file, node.start, end);
  const alias = local === name ? '' : local + ' → ';
  const prefix = catalogue ? '' : relative(process.cwd(), path) + ':';
  console.log(prefix + node.loc.start.line + '  ' + alias + signature);
  if (related) {
    for (const word of new Set(signature.match(/[A-Za-z_$][\w$]*/g))) {
      if (type(file.defs.get(word)?.node)) show(file, word, word, false);
    }
  }
  return true;
};

const picked = selections.map(({path, first, last}) => ({file: load(resolve(path)), first, last}));
if (catalogue) {
  // New chapters have no call sites yet. Show exports from only the active
  // kit and the video's local helpers. A bare name points to its definition.
  for (const path of kit) {
    const file = load(resolve(path));
    if (!file) continue;
    console.log(relative(process.cwd(), file.path));
    for (const [name, entry] of file.defs) if (entry.exported) show(file, name, name);
  }
  if (!shown.size) console.log('No local kit exports found.');
} else if (names.length === 1 && names[0] === 'used') {
  // Only direct calls and JSX elements inside the selected declaration.
  for (const {file, first, last} of picked) {
    const visit = (node) => {
      if (!node || typeof node !== 'object') return;
      if (Array.isArray(node)) return node.forEach(visit);
      if (!node.loc || node.loc.end.line < first || node.loc.start.line > last) return;
      const local = node.type === 'CallExpression' ? node.callee.name :
        node.type === 'JSXOpeningElement' ? node.name.name : null;
      if (local && node.loc.start.line >= first) {
        const {file: src, name} = target(file, local);
        show(src, name, local);
      }
      for (const child of Object.values(node)) visit(child);
    };
    if (file && first) visit(file.program);
  }
  if (!shown.size) console.log('No direct local component or helper declarations found. Use --api with specific names.');
} else {
  for (const local of names) {
    let found = false;
    for (const {file} of picked) {
      if (!file) continue;
      const {file: src, name} = target(file, local);
      if (show(src, name, local)) found = true;
    }
    if (found) continue;
    for (const path of fallback) {
      const file = load(resolve(path));
      if (file?.defs.get(local)?.exported && show(file, local, local)) found = true;
    }
    if (!found) console.log('No local definition found for ' + local);
  }
}
