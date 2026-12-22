// Rewrite only a previously generated declaration. Parse the live chapter so a
// commented-out copy, template literal or nested component can never be the target.
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';

const parse = createRequire(import.meta.url)('@babel/parser').parse;
const {number, sid, current, original, updated} = JSON.parse(readFileSync(0, 'utf8'));
const scene = 'Scene' + number;
const sound = 'sound' + number;
const requireMatch = (ok, message) => {
  if (!ok) throw new Error(message);
};

function chapter(text) {
  const {body} = parse(text, {plugins: ['typescript', 'jsx'], sourceType: 'module'}).program;
  const code = (node) => node ? text.slice(node.start, node.end) : '';
  const declarations = new Map();
  const imports = new Map();
  for (const node of body) {
    if (node.type === 'ImportDeclaration') {
      for (const item of node.specifiers) {
        const name = item.local.name;
        imports.set(name, {source: node.source.value, item: code(item), type: node.importKind, kind: item.type});
      }
    }
    const decl = node.type === 'ExportNamedDeclaration' ? node.declaration : node;
    if (decl?.type !== 'VariableDeclaration' || decl.declarations.length !== 1) continue;
    const key = decl.declarations[0].id.name;
    if (key === scene || key === sound || key === 'scenes' || key === 'sounds') declarations.set(key, node);
  }
  const get = (key) => declarations.get(key);
  requireMatch(get(scene) && get('scenes') && get('sounds'), 'Missing scene or export declarations');
  return {text, code, get, imports};
}

function revise(source, last, next) {
  const code = (key) => source.code(source.get(key));
  for (const key of [scene, sound, 'scenes', 'sounds']) {
    requireMatch(code(key) === last.code(last.get(key)), key + ' was edited by hand');
  }
  const edits = [];
  const replace = (node, replacement) => edits.push([node.start, node.end, replacement]);
  let drawing = next.code(next.get(scene));
  const fx = next.code(next.get(sound));
  if (source.get(sound)) {
    const node = source.get(sound);
    // Remove the generated separator too, without consuming any author comments.
    const adjacent = source.text.slice(source.get(scene).end, node.start) === '\n';
    edits.push([node.start - (!fx && adjacent ? 1 : 0), node.end, fx]);
  } else if (fx) drawing += '\n' + fx;
  replace(source.get(scene), drawing);
  if (Boolean(fx) !== Boolean(source.get(sound))) {
    // The export matches the original generated map, so only literal properties are possible.
    const map = source.get('sounds').declaration.declarations[0].init;
    const props = map.properties.filter((p) => p.value.name !== sound).map(source.code);
    if (fx) props.push((sid.includes('-') ? "'" + sid + "'" : sid) + ': ' + sound);
    replace(map, '{' + props.join(', ') + '}');
  }
  const extra = [];
  for (const [name, spec] of next.imports) {
    const have = source.imports.get(name);
    if (have) {
      requireMatch(JSON.stringify(have) === JSON.stringify(spec), 'Check the import for ' + name);
    } else {
      requireMatch(!last.imports.has(name), 'Missing import for ' + name);
      const item = spec.kind === 'ImportSpecifier' ? '{' + spec.item + '}' : spec.item;
      extra.push("import " + item + " from '" + spec.source + "';\n");
    }
  }
  let text = source.text;
  for (const [start, end, edit] of edits.sort((a, b) => b[0] - a[0])) {
    text = text.slice(0, start) + edit + text.slice(end);
  }
  text = extra.join('') + text;
  chapter(text); // Catch local name conflicts or invalid output before any write.
  return text;
}

try {
  const last = chapter(original);
  const next = chapter(updated);
  // Maintain a pristine baseline. A handwritten sibling must never become eligible.
  console.log(JSON.stringify({current: revise(chapter(current), last, next), original: revise(last, last, next)}));
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
