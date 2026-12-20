// Establish a conservative proof for an isolated *display* edit. Only literal JSX
// text, geometry and colors in a private single-scene component may be ignored in
// the global fingerprint. Everything else (even whitespace outside those spans)
// stays in the global key. Ambiguous data, calls and media always use a full render.
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import {dirname, resolve} from 'node:path';
import {scenesOf} from './lib.mjs';
import {markers, trace, census} from './cutout.mjs';
import {displayText} from './display.mjs';
import {key, readsDisplay, stateRisk, visit} from './scene-state.mjs';

const hash = (s) => createHash('sha256').update(s).digest('hex');
const parse = createRequire(import.meta.url)('@babel/parser').parse;
const values = (obj) => {
  const map = new Map();
  if (obj?.type !== 'ObjectExpression') return null;
  for (const p of obj.properties) {
    if (p.type !== 'ObjectProperty' || p.computed || map.has(key(p.key))) return null;
    map.set(key(p.key), p.value);
  }
  return map;
};
const look = /^(?:x|y|x[12]|y[12]|cx|cy|r|rx|ry|w|h|size|width|height|left|top|bottom|right|gap|margin|padding|radius|color|backgroundColor|background|fill|stroke|strokeWidth|opacity|fontSize|fontWeight|textAnchor|letterSpacing|lineHeight|offset|align|textAlign|borderRadius|kicker|title|sub|label|line|cta|note|text|em)$/;
const literal = (n) => ['NumericLiteral', 'StringLiteral'].includes(n?.type);
const visible = (fn) => {
  const ranges = [];
  const add = (value) => ranges.push([value.start, value.end]);
  visit(fn, (n) => {
    if (n.type === 'JSXText' && n.value.trim()) add(n);
    if (n.type !== 'JSXAttribute' || n.name.type !== 'JSXIdentifier') return;
    const value = n.value?.type === 'JSXExpressionContainer' ? n.value.expression : n.value;
    if (look.test(n.name.name) && literal(value)) add(value);
    // App walkthroughs describe each caption and pan inline. Keep timings,
    // marks, tap targets, assets and all expressions in the broad key.
    if (['says', 'views'].includes(n.name.name) && value?.type === 'ArrayExpression') {
      for (const item of value.elements) {
        for (const [prop, val] of values(item) ?? []) {
          if ((n.name.name === 'says' && ['big', 'small', 'em'].includes(prop) && val.type === 'StringLiteral')
              || (n.name.name === 'views' && ['x', 'y', 'w', 'h'].includes(prop) && val.type === 'NumericLiteral')) add(val);
        }
      }
    }
    if (n.name.name === 'style') {
      for (const [prop, val] of values(value) ?? []) if (look.test(prop) && literal(val)) add(val);
    }
  });
  return ranges;
};

// In some footage projects a shared component forwards the rest of its
// props into a kit clip. Never touch a prop on that wrapper. An independent
// label can still be eligible under the stricter display-only test.
const delegatedClips = (ast) => {
  const forwarded = new Set();
  for (const item of ast.body) {
    const decl = item.declaration;
    if (item.type !== 'ExportNamedDeclaration' || decl?.kind !== 'const') continue;
    for (const {init} of decl.declarations) {
      if (init?.type !== 'ArrowFunctionExpression' || init.params.length !== 1) continue;
      const props = init.params[0];
      const rest = props.type === 'ObjectPattern' && props.properties.at(-1);
      if (rest?.type !== 'RestElement' || rest.argument.type !== 'Identifier') continue;
      visit(init.body, (node) => {
        if (node.type === 'JSXOpeningElement' && node.name.name === 'Clip' &&
            node.attributes.some((a) => a.type === 'JSXSpreadAttribute' && a.argument.name === rest.argument.name))
          forwarded.add(node);
      });
    }
  }
  return forwarded;
};

// Only the known kit components default to silence. Require directly named
// imports, JSX use and a statically zero or absent volume. A spread, forwarded
// component or dynamically controlled volume can change the mix.
const silentMedia = (ast, name, file, delegated = new Set()) => {
  const allowed = new Set();
  for (const item of ast.body) {
    // The name on the other side of a re-export is independent of any
    // local alias in the type namespace. Never mistake the runtime value
    // for a timing type named Clip.
    if (item.type === 'ExportNamedDeclaration' && item.source &&
        item.specifiers.some((s) => key(s.local) === name)) return false;
    if (item.type !== 'ImportDeclaration') continue;
    if (!item.specifiers.some((s) => key(s.imported) === name)) continue;
    if (!/\/kits\/(?:app|ad|explainer)$/.test(item.source.value)) return false;
    const kit = resolve(dirname(file), item.source.value);
    const permitted = name === 'Film' ? ['app'] : ['ad', 'explainer'];
    if (!permitted.some((k) => kit === resolve('src/kits', k))) return false;
    for (const s of item.specifiers) {
      if (key(s.imported) !== name) continue;
      if (s.type !== 'ImportSpecifier' || s.imported.name !== name || s.local.name !== name) return false;
      allowed.add(s.imported);
      allowed.add(s.local);
    }
  }
  const imported = allowed.size > 0;
  let ok = true;
  visit(ast, (node) => {
    if (delegated.size && node.type === 'TSTypeQuery' && node.exprName.name === name) allowed.add(node.exprName);
    if (node.type === 'TSTypeAliasDeclaration' && node.id.name === name) allowed.add(node.id);
    if (node.type === 'TSTypeReference' && node.typeName.name === name) allowed.add(node.typeName);
    if (node.type === 'JSXOpeningElement' && node.name.name === name) {
      if (!imported) ok = false;
      allowed.add(node.name);
      for (const a of node.attributes) {
        if (a.type === 'JSXSpreadAttribute' ? !delegated.has(node) : (a.name.name === 'vol' &&
            (a.value?.expression?.type !== 'NumericLiteral' || a.value.expression.value !== 0))) ok = false;
      }
    }
    if (node.type === 'JSXClosingElement' && node.name.name === name) allowed.add(node.name);
    if ((node.type === 'Identifier' || node.type === 'JSXIdentifier') && node.name === name && !allowed.has(node)) ok = false;
  });
  return ok;
};

// A private component can still publish its props to a later scene. Inspect
// the bindings of writes in all local helpers, not just the edited function.
// Independent per-call accumulators are fine. Treat escaped state as a miss.
const read = (filename, {text, ast}) => {
  const counts = new Map(), privateFns = new Map(), exported = new Map(), imports = new Map(), json = new Map();
  visit(ast, (n) => {
    if (n.type === 'Identifier' || n.type === 'JSXIdentifier') counts.set(n.name, (counts.get(n.name) ?? 0) + 1);
  });
  for (const item of ast.body) {
    if (item.type === 'ImportDeclaration' && item.specifiers.length === 1 &&
        item.specifiers[0].type === 'ImportDefaultSpecifier') json.set(item.specifiers[0].local.name, item.source.value);
    const decl = item.type === 'ExportNamedDeclaration' ? item.declaration : item;
    if (item.type === 'ImportDeclaration' && /^\.\/[\w-]+$/.test(item.source.value)) {
      for (const s of item.specifiers) imports.set(s.local.name, {file: item.source.value.slice(2), what:
        s.type === 'ImportNamespaceSpecifier' ? '*' : s.imported?.name});
    }
    if (decl?.type !== 'VariableDeclaration' || decl.kind !== 'const') continue;
    for (const {id, init} of decl.declarations) {
      if (id.type !== 'Identifier' || !init) continue;
      if (item !== decl) exported.set(id.name, init);
      else if (counts.get(id.name) === 2) {
        if (init.type === 'ArrowFunctionExpression') privateFns.set(id.name, init);
        else if (init.type === 'CallExpression' && init.callee.name === 'sceneOf' && ast.body.some((item) =>
          item.type === 'ImportDeclaration' && item.source.value === '../../../kits/diagram' &&
          item.specifiers.some((s) => s.local.name === 'sceneOf' && s.imported?.name === 'sceneOf'))) {
          privateFns.set(id.name, init);
        }
      }
    }
  }
  return {text, imports, privateFns, exported, filename, json, ast, counts, ranges: []};
};

// Narrower than the visual-edit proof. Reusing a shifted picture also requires
// that it cannot read another line's data or the absolute clock. Start with
// plain math and exam videos using only the shared kit and engine.
const localClock = (entry, parsed, files, dir) => {
  // This specific kit uses only relative drawing primitives. Re-audit
  // before accepting later revisions that could introduce media or clocks.
  if (!files.includes('src/kit.tsx') || hash(readFileSync('src/kit.tsx')) !== '9dc3a19c03c4d712dd74170765a328d403597dea29ba033e9aae81a791b4bedd') return false;
  const series = dir.split('/')[2];
  const shared = 'src/videos/' + series + '/_shared.tsx';
  const core = new Set(['src/Root.tsx', 'src/engine.tsx', 'src/kit.tsx', 'src/types.d.ts',
    dir + 'script.json', dir + 'timing.json', entry.filename, shared]);
  if (files.some((f) => !core.has(f)) || entry.exported.size !== 1) return false;
  const fields = values(entry.exported.values().next().value);
  if (!fields || [...fields.keys()].some((field) => !['id','script','timing','scenes','sounds','bed'].includes(field))) return false;
  for (const k of ['script','timing']) {
    // Exactly three Identifier occurrences for "import script..." and {script}:
    // import binding, property key and value. An alias or extra read declines.
    if (fields.get(k)?.name !== k || entry.json.get(k) !== './' + k + '.json' || entry.counts.get(k) !== 3) return false;
  }
  const traverse = createRequire(import.meta.url)('@babel/traverse').default;
  const builtins = new Set(['Array','Object','String','Number','Boolean','Math','Map','Set','Infinity','undefined','NaN']);
  for (const file of files.filter((f) => f === entry.filename || f === shared)) {
    const module = parsed.get(file);
    if (!module) return false;
    let ok = true;
    const level = file === shared ? '../../' : '../../../';
    const data = new Set();
    for (const item of module.ast.body) {
      const path = item.source?.value;
      if (!path) continue;
      if (item.type !== 'ImportDeclaration') return false;
      if (file === entry.filename && ['./script.json','./timing.json'].includes(path)) {
        if (data.has(path)) return false;
        data.add(path);
      } else if (path === level + 'engine') {
        if (item.specifiers.some((s) => !['said','SceneProps','VideoDef','Word','Cue'].includes(key(s.imported)))) return false;
      } else if (path === 'react') {
        if (item.specifiers.length !== 1 || item.specifiers[0].type !== 'ImportDefaultSpecifier' ||
            item.specifiers[0].local.name !== 'React') return false;
      } else if (path !== level + 'kit' && !(file === entry.filename && path === '../_shared')) return false;
    }
    traverse({type: 'File', program: module.ast}, {
      'ThisExpression|MetaProperty|Import|ImportExpression|TSImportEqualsDeclaration|TSModuleDeclaration'() {ok = false;},
      ReferencedIdentifier(p) {
        if (p.findParent((a) => a.isTSType() || a.isTSTypeAliasDeclaration() || a.isTSInterfaceDeclaration())) return;
        const name = p.node.name;
        if (name === 'React') {
          if (p.key !== 'object' || !['Fragment','FC'].includes(p.parent.property?.name)) ok = false;
        } else if (name === 'Math') {
          if (p.key !== 'object' || p.parent.computed || p.parent.property?.name === 'random') ok = false;
        } else if (!builtins.has(name) && !p.scope.getBinding(name)) ok = false;
      },
      JSXOpeningElement(p) {
        const tag = p.node.name;
        if (tag.type === 'JSXMemberExpression' && key(tag.object) === 'React' && key(tag.property) === 'Fragment') return;
        if (tag.type !== 'JSXIdentifier' || /^(audio|video|source|img|image|embed|iframe|object|script|style|link|canvas)$/i.test(tag.name)) ok = false;
      },
      JSXSpreadAttribute() {ok = false;},
      JSXAttribute(p) {
        if (p.node.name.type !== 'JSXIdentifier' || /^(ref$|dangerouslySetInnerHTML$|src|href$|on[A-Z])/.test(p.node.name.name)) ok = false;
      },
      'StringLiteral|TemplateElement'(p) {
        if (/url\s*\(\s*(?!#)/i.test(p.node.value?.cooked ?? p.node.value ?? '')) ok = false;
      },
    });
    if (!ok) return false;
  }
  return true;
};

export const analyze = (video, files, expected, observe = undefined) => {
  const dir = 'src/videos/' + video + '/';
  const timeline = scenesOf(video);
  const ids = timeline.map((s) => s.id);
  if (!ids.length || new Set(ids).size !== ids.length) return null;
  const continuous = ids.length === 1;
  if (continuous && (expected || JSON.parse(readFileSync(dir + 'script.json', 'utf8')).type !== 'cutout')) return null;
  const modules = new Map();
  const parsed = new Map();
  let onlyText = false;
  // Any potential change to a media soundtrack requires a full render.
  for (const f of files) {
    if (!/\.tsx?$/.test(f) || /^src\/(?:Root|engine)\.tsx$/.test(f)) continue;
    const text = readFileSync(f, 'utf8');
    if (/@jsx\b|@jsxImportSource\b/.test(text)) return null;
    // Reviewed platform modules own media, fonts, canvas and model loaders.
    // Every other TS dependency, even helpers outside src/videos, is author
    // code. Do not exempt a file merely because it isn't a scene or chapter.
    const kit = /^src\/(?:kit|kits\/(?:ad|app|cutout|diagram|explainer|news|particles|parts|props|shared|sketch|story))\.tsx$/.test(f);
    if (kit && /\/(?:app|ad|explainer)\.tsx$/.test(f)) continue;
    if (/\b(?:Audio|OffthreadVideo|Html5Audio|Html5Video|Video|AudioContext|useAudioData|registerAsset)\b|@remotion\/media|<(?:audio|video)\b|import\s*\*\s*as\s+\w+\s+from\s+['"][^'"]*kits\//.test(text)) return null;
    const escaped = /\\[ux]/.test(text);
    if (!kit || /\b(?:Clip|Film)\b|export\s*\*/.test(text) || escaped) {
      const ast = parse(text, {sourceType: 'module', plugins: ['jsx', 'typescript']}).program;
      parsed.set(f, {text, ast});
      for (const item of ast.body) {
        const path = item.source?.value;
        if (!path) continue;
        if (path === '@remotion/media' || item.specifiers?.some((s) =>
          ['Audio', 'OffthreadVideo', 'Html5Audio', 'Html5Video', 'Video'].includes(key(s.imported ?? s.local)))) return null;
        if (/\/kits\/(?:ad|app|explainer)(?:\.[jt]sx?)?$/.test(path) &&
            (item.type === 'ExportAllDeclaration' || item.specifiers?.some((s) =>
              ['ExportNamespaceSpecifier', 'ImportNamespaceSpecifier'].includes(s.type)))) return null;
      }
      for (const name of ['Clip', 'Film']) {
        if ((!text.includes(name) && !escaped) || silentMedia(ast, name, f)) continue;
        if (continuous || name !== 'Clip' || !silentMedia(ast, name, f, delegatedClips(ast))) return null;
        onlyText = true;
      }
      if (!continuous && !kit) {
        const risk = stateRisk(ast, f);
        if (risk === 'shared' || readsDisplay(ast)) return null;
        if (risk === 'display') onlyText = true;
      }
    }
  }
  const overlays = files.includes('src/kits/explainer.tsx') && process.env.VIDEO_OVERLAY_TRACE !== '0';
  const textOnly = onlyText || overlays ? displayText(parsed, files, readsDisplay) : null;
  const get = (name) => {
    const file = dir + name + '.tsx';
    if (!files.includes(file)) return null;
    if (!modules.has(file)) modules.set(file, read(file, parsed.get(file)));
    return modules.get(file);
  };
  const entry = get('index');
  if (!entry) return null;
  // The frame clock used to decide which packets can be kept must be this
  // composition's actual script/timing pair. A derived or reordered map is unsafe.
  const clock = (id, script, timing) => {
    const source = (node) => {
      while (node?.type === 'TSAsExpression' || node?.type === 'TSSatisfiesExpression') node = node.expression;
      return node?.type === 'Identifier' && entry.json.get(node.name);
    };
    return id?.value === video.split('/')[1] && source(script) === './script.json' && source(timing) === './timing.json';
  };
  const targets = new Map();
  const used = new Set();
  const bindings = new Set();
  const add = (id, file, component) => {
    if (!ids.includes(id) || targets.has(id)) throw new Error('ambiguous scene map');
    targets.set(id, {file, component});
  };
  const wrapper = (name, path) => entry.ast.body.some((item) =>
    item.type === 'ImportDeclaration' && item.source.value === path &&
    item.specifiers.some((s) => s.local.name === name && s.imported?.name === name));
  for (const [name, def] of entry.exported) {
    if (expected && name !== expected) continue;
    // A second reference to the exported video can alias or destructure its
    // scene table. A member-expression check alone misses those references.
    if (def.type === 'CallExpression' && def.callee.name === 'podcastVideo') {
      if (continuous || entry.counts.get(name) !== 1 || !wrapper('podcastVideo', '../_podcast/video')) return null;
      if (def.arguments.length !== 5 || !clock(def.arguments[0], def.arguments[2], def.arguments[3])) return null;
      const table = def.arguments.at(-1);
      if (table?.type !== 'ObjectExpression') return null;
      for (const prop of table.properties) {
        if (prop.type === 'ObjectProperty' && !prop.computed) add(key(prop.key), entry, prop.value);
        else if (prop.type === 'SpreadElement') {
          const ref = entry.imports.get(prop.argument.name);
          if (ref?.what !== 'diagrams' || entry.counts.get(prop.argument.name) !== 2) return null;
          bindings.add(prop.argument.name);
          const mod = get(ref.file);
          const rows = values(mod?.exported.get('diagrams'));
          if (!rows) return null;
          for (const [id, comp] of rows) add(id, mod, comp);
        } else return null;
      }
      continue;
    }
    const app = def.type === 'CallExpression' && def.callee.name === 'app';
    if (app && !wrapper('app', '../../../kits/app')) return null;
    const data = app ? def.arguments[1] : def;
    const fields = values(data);
    const table = values(fields?.get('scenes'));
    if (!table || table.size !== ids.length || ids.some((id) => !table.has(id))) continue;
    if (continuous && (app || fields.get('look')?.name !== 'CUTOUT' ||
        !wrapper('CUTOUT', '../../../kits/cutout') || !fields.get('scenes'))) return null;
    if (entry.counts.get(name) !== 1 || !clock(fields.get('id'), fields.get('script'), fields.get('timing'))) return null;
    for (const [id, comp] of table) {
      if (comp.type === 'Identifier') add(id, entry, comp);
      else if (comp.type === 'MemberExpression' &&
               (comp.computed ? comp.property.type === 'StringLiteral' && comp.property.value === id : comp.property.name === id) &&
               comp.object.type === 'MemberExpression' && !comp.object.computed && comp.object.property.name === 'scenes') {
        const ref = entry.imports.get(comp.object.object.name);
        if (ref?.what !== '*') return null;
        used.add(comp.object);
        bindings.add(comp.object.object.name);
        const mod = get(ref.file);
        add(id, mod, values(mod?.exported.get('scenes'))?.get(id));
      } else return null;
    }
  }
  if (targets.size !== ids.length) return null;
  // A second import, a re-export or a destructured namespace can make a
  // chapter's pixels observable in another scene, even under a different name.
  const privateModules = new Set([...modules.keys()].map((f) => resolve(f.slice(0, -4))));
  for (const file of files) {
    if (!/\.tsx?$/.test(file)) continue;
    const text = readFileSync(file, 'utf8');
    if (/\b(?:import|require)\s*\(/.test(text)) return null;
    if (!/\b(?:from|import)\s*['"]\./.test(text)) continue;
    // Inspect imports from files in or referring to the active video. This
    // includes helpers that are outside the chapter map itself.
    if (!file.startsWith(dir) && !text.includes(video.split('/')[1])) continue;
    const ast = parsed.get(file)?.ast ?? parse(text, {sourceType: 'module', plugins: ['jsx', 'typescript']}).program;
    for (const item of ast.body) {
      const path = item.source?.value;
      if (!path?.startsWith('.')) continue;
      const target = resolve(dirname(file), path.replace(/\.(?:js|tsx?)$/, ''));
      if (!privateModules.has(target) && !privateModules.has(resolve(target, 'index'))) continue;
      if (file !== entry.filename || item.type !== 'ImportDeclaration' || item.specifiers.length !== 1 ||
        !bindings.has(item.specifiers[0].local.name)) return null;
    }
  }
  for (const name of bindings) {
    if (entry.imports.get(name).what !== '*') continue;
    let references = 1; // the import declaration
    visit(entry.ast, (n) => {
      if (n.type === 'MemberExpression' && n.object.name === name &&
          (used.has(n) || !n.computed && n.property.name === 'sounds')) references++;
    });
    if (references !== entry.counts.get(name)) return null;
  }
  // A scene invoked from any other scene could change pixels outside its own
  // interval. Only permit the exact chapter lookups recorded in the map.
  let shared = false;
  for (const file of modules.values()) {
    if (file !== entry && ['scenes', 'diagrams'].some((name) =>
      file.exported.has(name) && file.counts.get(name) !== 1)) return null;
    visit(file.ast, (n) => {
      if (['MemberExpression', 'OptionalMemberExpression'].includes(n.type)
          && ['diagrams', 'scenes'].includes(key(n.property)) && !used.has(n)
          && !(n.object.type === 'Identifier' && file.json.get(n.object.name) === './script.json')) shared = true;
    });
  }
  if (shared) return null;
  const scenes = {};
  for (const {id, start, n} of timeline) {
    const {file, component} = targets.get(id);
    if (component?.type !== 'Identifier') continue;
    const fn = file.privateFns.get(component.name);
    if (!fn) continue;
    if (continuous) {
      if (file !== entry || start !== 0 || fn.type !== 'ArrowFunctionExpression') return null;
      const plan = markers(file, fn, visit, hash);
      if (!plan) return null;
      const signature = hash(file.text);
      scenes[id] = {start, end: n, hash: signature, targets: plan.targets};
      file.ranges.push(...plan.ranges);
      observe?.(file, plan, n, signature);
      continue;
    }
    // A diagram keeps its global clock, camera, shared board and proof panels
    // in the broad key. Only its two scene-private title strings can change.
    const events = [];
    const screened = (onlyText || (overlays && n > 180)) && textOnly(file, fn, events);
    const ranges = onlyText ? screened : fn.type === 'CallExpression'
      ? fn.arguments.slice(2, 4).filter((a) => a.type === 'StringLiteral').map((a) => [a.start, a.end])
      : visible(fn);
    if (!ranges.length) continue;
    scenes[id] = {start, end: start + n, hash: hash(file.text.slice(fn.start, fn.end))};
    file.ranges.push(...ranges);
    if (overlays && events.length && n > 180 && !file.text.includes('__clip')) {
      const spans = events.map(({text}) => [text.start, text.end]);
      const parts = [];
      let prev = fn.start;
      for (const [a, b] of spans) {
        parts.push(file.text.slice(prev, a));
        prev = b;
      }
      parts.push(file.text.slice(prev, fn.end));
      const labels = {code: hash(JSON.stringify(parts)), targets: spans.map(([a, b]) => hash(file.text.slice(a, b)))};
      scenes[id].labels = labels;
      if (observe) observe(file, {events, ret: fn.body.body.at(-1), labels, id}, n, labels.code);
    }
  }
  if (!Object.keys(scenes).length) return null;
  const neutral = {};
  for (const file of modules.values()) {
    if (!file.ranges.length) continue;
    let pos = 0;
    const pieces = [];
    for (const [start, end] of file.ranges.sort((a, b) => a[0] - b[0])) {
      if (start < pos) return null;
      pieces.push(file.text.slice(pos, start));
      pos = end;
    }
    pieces.push(file.text.slice(pos));
    neutral[file.filename] = hash(JSON.stringify(pieces));
  }
  const result = {neutral, scenes, total: timeline.at(-1).start + timeline.at(-1).n};
  if (!expected && !onlyText && !continuous && localClock(entry, parsed, files, dir))
    result.narration = timeline.map(({id, start, n}) => [id, start, start + n]);
  return result;
};

// Only instrument the exact source that the build's dependency scan approved.
export const monitor = (video, expectedHash) => {
  let result;
  const map = analyze(video, ['src/videos/' + video + '/index.tsx'], undefined, (file, plan, frames, signature) => {
    if (signature === expectedHash) result = trace(file, plan, frames, signature);
  });
  return map && result;
};

// A verified generated Short renders the same components under its own
// independent scene clock. Short code and both timing files remain global.
export const inspect = ({video, files, parent}, observe = undefined) => {
  if (!parent) return analyze(video, files, undefined, observe);
  const index = 'src/videos/' + video + '/index.tsx';
  if (!files.includes(index)) return null;
  const plan = analyze(parent.video, files.filter((p) => p !== index), parent.name, observe);
  if (!plan) return null;
  const timeline = scenesOf(video);
  const scenes = {};
  for (const {id, start, n} of timeline) {
    if (Object.hasOwn(plan.scenes, id)) scenes[id] = {...plan.scenes[id], start, end: start + n};
  }
  if (!Object.keys(scenes).length || timeline.length < 2) return null;
  return {neutral: plan.neutral, scenes, total: timeline.at(-1).start + timeline.at(-1).n};
};


// Observe the guard as each JSX expression evaluates. We never evaluate it
// twice. A missing or contradictory frame loses the optimization.
export const labelMonitor = (request) => {
  const plans = new Map();
  const proof = inspect(request, (file, plan) => {
    if (plan.events) plans.set(plan.id, {file, plan});
  });
  if (!proof || !plans.size) return;
  const changes = new Map(), records = new Map();
  for (const [id, scene] of Object.entries(proof.scenes)) {
    if (!scene.labels || !plans.has(id) || scene.end - scene.start <= 180) continue;
    const {file, plan: {ret, events, labels}} = plans.get(id);
    const record = census(scene.end - scene.start, labels.code, labels.targets.length);
    records.set(id, record);
    if (!changes.has(file)) changes.set(file, []);
    const edits = changes.get(file);
    edits.push([ret.start, ';const __clip=[];try{'],
      [ret.end, '}finally{console.log("' + record.key + '"+((t*30+.5)|0)+":"+__clip.join(",")+"!")}']);
    events.forEach(({start, end}, i) => {
      edits.push([start, '((v)=>{if(typeof v!=="number"||!(v<=.01))__clip.push('+i+');return v})(('], [end, '))']);
    });
  }
  if (!records.size) return;
  const config = (c) => {
    for (const [file, edits] of changes) {
      const after = edits.sort((a,b) => b[0] - a[0]).reduce((s, [i, str]) => s.slice(0, i) + str + s.slice(i), file.text);
      c.module.rules.unshift({test: /\.tsx$/, include: [resolve(file.filename)], enforce: 'pre',
        use: [{loader: resolve('scripts/trace-loader.cjs'), options: {before: file.text, after}}]});
    }
    return c;
  };
  const log = (text) => {
    if (text.startsWith('CUT-')) for (const r of records.values()) r.log(text);
  };
  const data = () => Object.fromEntries([...records].map(([id, r]) => [id, r.data()]).filter(([, v]) => v));
  return {config, log, data};
};

if (process.argv[1]?.endsWith('/edits.mjs')) {
  console.log(JSON.stringify(inspect(JSON.parse(readFileSync(0, 'utf8')))));
}
