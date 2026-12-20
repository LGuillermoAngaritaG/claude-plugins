// A continuous cutout can move the camera and reuse an object across many lines.
// Record the frames on which eligible JSX is actually evaluated in the final
// browser. Never infer object lifetimes from line breaks, asset names or opacity.
import {randomBytes} from 'node:crypto';
import {createRequire} from 'node:module';
import {resolve} from 'node:path';

const geometry = /^(?:x|y|x1|x2|y1|y2|cx|cy|w|h|width|height|size|r|rx|ry|strokeWidth|fontSize|fontWeight|letterSpacing|rot)$/;
const shape = /^(?:text|circle|rect|line|path|ellipse|g|polyline|polygon|svg)$/;
const number = (n) => n?.type === 'NumericLiteral' && Number.isFinite(n.value);
const direct = (obj, name) => obj?.properties?.some((p) => p.type === 'ObjectProperty' && !p.computed &&
  p.key.name === name && p.value.type === 'Identifier' && p.value.name === name);

// Verify bindings, not identifier spellings. A local accumulator is harmless,
// but a module array or counter could leak state between out-of-order frames.
const imports = new Set(['react', 'remotion', '../../../engine', '../../../kits/cutout',
  './script.json', './timing.json', './sprites.json']);
const builtin = new Set(['Math', 'Object', 'Number', 'Array', 'String', 'Boolean', 'parseInt',
  'Infinity', 'NaN', 'Error', 'undefined', 'encodeURIComponent', 'Set']);
const methods = new Set([
  'reduce', 'map', 'slice', 'join', 'round', 'from', 'sin', 'cos', 'filter', 'floor',
  'max', 'abs', 'exp', 'min', 'entries', 'toFixed', 'includes', 'replace', 'hypot', 'some',
  'startsWith', 'values', 'indexOf', 'atan2', 'ceil', 'keys', 'toLowerCase', 'concat',
  'endsWith', 'log', 'has', 'toLocaleString',
]);
const sameOwner = (path, binding) => {
  const scope = path.getFunctionParent();
  return scope && binding?.path.isVariableDeclarator() && binding.path.getFunctionParent() === scope;
};

// Sprite offsets may be corrected at module initialization, including by an
// arrow function whose only uses are direct calls at the top level.
const setup = (path) => {
  const fn = path.getFunctionParent();
  if (!fn) return true;
  const declarator = fn.parentPath;
  if (!fn.isArrowFunctionExpression() || !declarator.isVariableDeclarator() ||
      !declarator.parentPath.parentPath.isProgram()) return false;
  const binding = declarator.scope.getBinding(declarator.node.id.name);
  return binding?.constant && binding.referencePaths.every((ref) =>
    ref.key === 'callee' && ref.parentPath.isCallExpression() && !ref.getFunctionParent());
};

const stateless = (file) => {
  if (file.text.includes('__clip')) return;
  const bound = new Map();
  for (const item of file.ast.body) {
    if (item.type === 'ImportDeclaration') {
      if (!imports.has(item.source.value)) return;
      for (const s of item.specifiers) {
        if (s.type === 'ImportNamespaceSpecifier' || (s.imported && s.imported.name !== s.local.name)) return;
        bound.set(s.local.name, item.source.value);
      }
    }
  }
  if (bound.get('CUTOUT') !== '../../../kits/cutout') return;
  let valid = true;
  const reject = (path) => {valid = false; path.stop();};
  // Lazy import keeps unrelated scene checks and previews cheap.
  const traverse = createRequire(import.meta.url)('@babel/traverse').default;
  traverse({type: 'File', program: file.ast}, {
    'AwaitExpression|ObjectMethod|Class|OptionalCallExpression|TaggedTemplateExpression': reject,
    NewExpression(p) {if (!['Error', 'Set'].includes(p.node.callee.name)) reject(p);},
    UnaryExpression(p) {if (p.node.operator === 'delete') reject(p);},
    ReferencedIdentifier(p) {
      const name = p.node.name;
      if (p.node.type !== 'Identifier' || p.parentPath.isTSTypeAliasDeclaration() ||
          p.findParent((parent) => parent.isTSType())) return;
      if (builtin.has(name) ? p.scope.getBinding(name) : !p.scope.getBinding(name)) reject(p);
    },
    Identifier(p) {
      if (p.node.name === 'Math' && p.scope.getBinding('Math') ||
          /^(?:console|random|prototype|constructor|toString|props|defaultProps|ref|use(?!Context$)[A-Z].*)$/.test(p.node.name)) reject(p);
    },
    'ForInStatement|ForOfStatement'(p) {if (p.node.left.type !== 'VariableDeclaration') reject(p);},
    'AssignmentExpression|UpdateExpression'(p) {
      const lhs = p.node.left ?? p.node.argument;
      if (lhs.object?.name === 'S' && p.node.operator === '=' && setup(p)) return;
      const binding = lhs.type === 'Identifier' && p.scope.getBinding(lhs.name);
      if (!binding || binding.kind !== 'let' || !sameOwner(p, binding)) reject(p);
    },
    CallExpression(p) {
      const f = p.node.callee;
      if (f.type === 'MemberExpression') {
        if (!f.computed && methods.has(f.property.name)) return;
        if (!f.computed && f.property.name === 'reverse' && f.object.type === 'ArrayExpression') return;
        if (!f.computed && f.property.name === 'push' && f.object.type === 'Identifier') {
          const binding = p.scope.getBinding(f.object.name);
          if (sameOwner(p, binding) && binding.constant && binding.path.node.init?.type === 'ArrayExpression') return;
        }
        return reject(p);
      }
      if (f.type === 'ArrowFunctionExpression') return;
      if (f.type !== 'Identifier') return reject(p);
      const binding = p.scope.getBinding(f.name);
      const init = binding?.path.node.init;
      if (init?.type === 'ArrowFunctionExpression' || binding?.path.isFunctionDeclaration() ||
          !binding && builtin.has(f.name)) return;
      if (init?.type === 'CallExpression' && init.callee.type === 'Identifier' &&
          binding.path.scope.getBinding(init.callee.name)?.path.node.init?.body?.type === 'ArrowFunctionExpression') return;
      if (binding?.kind === 'module' && (bound.get(f.name) === '../../../kits/cutout' ||
          f.name === 'said' && bound.get(f.name) === '../../../engine' ||
          f.name === 'staticFile' && bound.get(f.name) === 'remotion' ||
          f.name === 'useContext' && bound.get(f.name) === 'react' &&
          file.text.slice(p.node.start, p.node.end) === 'useContext(Internals.CanUseRemotionHooks)')) return;
      reject(p);
    },
  });
  return valid && bound;
};

// A scale of zero is not a proof of invisibility. Require the actual first
// statement to return null, with the tested prop supplied directly by the JSX.
const earlyExit = (fn) => {
  const first = fn.body.body?.[0], test = first?.test;
  if (first?.type === 'IfStatement' && !first.alternate && first.consequent.type === 'ReturnStatement'
      && first.consequent.argument?.type === 'NullLiteral' && test?.type === 'BinaryExpression'
      && ['<', '<='].includes(test.operator) && test.left.name === 's' && number(test.right)
      && direct(fn.params[0], 's')) return test.operator + test.right.value;
};

// Only simple local SVG helpers, never a component that could read a changed
// prop from an effect, a media element, a callback, or a second component.
const pure = (fn, visit) => {
  if (fn?.type !== 'ArrowFunctionExpression' || fn.async || fn.params.length !== 1 || fn.params[0].type !== 'ObjectPattern') return false;
  // Evaluating parameter defaults precedes the early exit. Only allow plain
  // data and fixed palette lookups; a default computed from text can throw.
  for (const p of fn.params[0].properties) {
    if (p.type !== 'ObjectProperty' || p.computed || p.key.type !== 'Identifier') return false;
    if (p.value.type === 'Identifier') continue;
    const init = p.value.right;
    if (p.value.type !== 'AssignmentPattern' || p.value.left.type !== 'Identifier' ||
        !(number(init) || init?.type === 'StringLiteral' || init?.type === 'MemberExpression' &&
          !init.computed && init.object.name === 'C')) return false;
  }
  let valid = true;
  visit(fn, (n) => {
    if (n.type === 'JSXOpeningElement' && !shape.test(n.name.name)) valid = false;
    if (['AssignmentExpression', 'UpdateExpression', 'JSXSpreadAttribute', 'FunctionExpression'].includes(n.type)
        || n.type === 'ArrowFunctionExpression' && n !== fn) valid = false;
    if (n.type === 'CallExpression' && !(n.callee.type === 'MemberExpression' &&
        n.callee.object.name === 'Math' && /^(abs|max|min|sin|cos|round)$/.test(n.callee.property.name))) valid = false;
  });
  return valid;
};

export const markers = (file, fn, visit, hash) => {
  const ret = fn.body.body?.at(-1);
  if (fn.async || ret?.type !== 'ReturnStatement' || !direct(fn.params[0], 't')) return;
  const imports = stateless(file);
  if (!imports) return;
  const defs = new Map(file.ast.body.filter((n) => n.type === 'VariableDeclaration').flatMap((n) =>
    n.declarations.map((d) => [d.id.name, d.init])));
  // A local binding could shadow the reviewed helper or a kit wrapper.
  const names = new Map();
  visit(file.ast, (n) => {
    if (n.type === 'Identifier') names.set(n.name, (names.get(n.name) ?? 0) + 1);
  });
  const helpers = new Map();
  for (const name of ['Tag', 'Coin']) {
    const component = defs.get(name);
    if (names.get(name) === 1 && pure(component, visit)) helpers.set(name, earlyExit(component));
  }
  const before = file.text, ranges = [], targets = [], actions = [];
  const wrap = (node, left, right) => actions.push([node.start, left], [node.end, right]);
  const walk = (node, conditional = false) => {
    if (node?.type === 'JSXExpressionContainer') return walk(node.expression, conditional);
    if (node?.type === 'LogicalExpression' && node.operator === '&&') return walk(node.right, true);
    if (node?.type === 'ConditionalExpression') {
      walk(node.consequent, true);
      walk(node.alternate, true);
      return;
    }
    if (node?.type !== 'JSXElement' && node?.type !== 'JSXFragment') return;
    const open = node.openingElement, name = open?.name.name;
    if (open && (helpers.has(name) || shape.test(name)) &&
        open.attributes.every((a) => a.type === 'JSXAttribute' && a.name.type === 'JSXIdentifier' &&
          !['ref', 'key'].includes(a.name.name)) &&
        new Set(open.attributes.map((a) => a.name.name)).size === open.attributes.length) {
      const attrs = open.attributes.map((a) => [a.name.name, a.value?.expression ?? a.value]);
      const scale = open.attributes.find((a) => a.name.name === 's')?.value;
      const gate = helpers.get(name);
      const check = gate && scale?.type === 'JSXExpressionContainer' && scale.expression.type !== 'JSXEmptyExpression';
      const items = attrs.filter(([k, v]) => geometry.test(k) && number(v)
        || name === 'Tag' && k === 'text' && v?.type === 'StringLiteral');
      const numeric = items.find(([, v]) => number(v))?.[1];
      if (items.length && (check || conditional && numeric)) {
        const push = '__clip.push(' + targets.length + ')';
        ranges.push(...items.map(([, v]) => [v.start, v.end]));
        targets.push(hash(JSON.stringify(items.map(([k, v]) => [k, before.slice(v.start, v.end)]))));
        if (check) wrap(scale.expression, '((v)=>{if(typeof v!=="number"||!(v' + gate + '))' + push + ';return v})((', '))');
        else wrap(numeric, '(' + push + ',', ')');
      }
    }
    if (open && !['div', 'svg', 'g'].includes(name) && !(names.get(name) === 2 &&
        (name === 'AbsoluteFill' && imports.get(name) === 'remotion' ||
         ['Layer', 'Svg'].includes(name) && imports.get(name) === '../../../kits/cutout'))) return;
    for (const child of node.children) walk(child, conditional);
  };
  walk(ret.argument);
  if (!targets.length) return;
  return {ranges, targets, transform: (key) => {
    const lines = [...actions, [ret.start, ';const __clip=[];try{'],
      [ret.end, '}finally{console.log("' + key + '"+Math.round(t*30)+":"+__clip.join(",")+"!")}']];
    return lines.sort((a, b) => b[0] - a[0]).reduce((s, [i, fragment]) => s.slice(0, i) + fragment + s.slice(i), before);
  }};
};

// Require a complete frame census and identical marks on every repeated frame.
// The nonce and terminator distinguish our messages from author logs and truncation.
export const trace = (file, plan, frames, signature) => {
  const record = census(frames, signature, plan.targets.length);
  const after = plan.transform(record.key);
  const config = (c) => {
    c.module.rules.unshift({test: /\.tsx$/, include: [resolve(file.filename)], enforce: 'pre',
      use: [{loader: resolve('scripts/trace-loader.cjs'), options: {before: file.text, after}}]});
    return c;
  };
  return {...record, config};
};

export const census = (frames, signature, count) => {
  const key = 'CUT-' + randomBytes(12).toString('hex') + '-';
  const rows = new Map();
  let valid = true;
  const log = (text) => {
    if (!text.startsWith(key)) return;
    const line = /^(\d+):((?:\d+(?:,\d+)*)?)!$/.exec(text.slice(key.length));
    if (!line) {valid = false; return;}
    const i = Number(line[1]);
    if (i >= frames || rows.has(i) && rows.get(i) !== line[2]) valid = false;
    rows.set(i, line[2]);
  };
  const data = () => {
    if (!valid || rows.size !== frames) return null;
    const spans = Array(count).fill(null);
    for (const [i, marks] of rows) {
      if (!marks) continue;
      for (const id of marks.split(',').map(Number)) {
        if (id >= spans.length) return null;
        const [a, b] = spans[id] ?? [i, i + 1];
        spans[id] = [Math.min(a, i), Math.max(b, i + 1)];
      }
    }
    return {signature, frames, spans};
  };
  return {key, log, data};
};
