// Conservative second path for compositions containing mutable 3D helpers.
// Trace each text child from its JSX site to rendered text or geometry.
// Unknown calls, effects, spreads and writes leave that literal in the global key.
import {createRequire} from 'node:module';
import {dirname, resolve} from 'node:path';
import {readFileSync} from 'node:fs';

const require = createRequire(import.meta.url);
const host = /^(?:div|span|p|b|i|small|em|strong|h[1-6]|svg|g|text|tspan|path|rect|line|circle|ellipse)$/;
const axis = /^(?:x|y|x[12]|y[12]|cx|cy|rx|ry|width|height|data-tag-line)$/;
const arithmetic = (p) => p.isBinaryExpression() && ['+', '-', '*', '/'].includes(p.node.operator);
const length = (p) => p.isMemberExpression() && !p.node.computed && p.node.property.name === 'length';

// Accept a simple function measuring a string, e.g. t => 32 + 12 * t.length.
// Its body has no free variables or calls.
const measure = (fn) => {
  if (!fn?.isArrowFunctionExpression() || fn.node.async || fn.node.params.length !== 1) return false;
  const param = fn.node.params[0];
  if (param.type !== 'Identifier') return false;
  const pure = (q) => q.isNumericLiteral() || (length(q) && q.node.object.name === param.name) ||
    (arithmetic(q) && pure(q.get('left')) && pure(q.get('right')));
  return pure(fn.get('body'));
};


// A numeric opacity is only a bound when the actual helper returns null
// before drawing anything. A transparent object can still move its siblings.
const guarded = (fn) => {
  if (!fn?.isArrowFunctionExpression() || fn.node.body.type !== 'BlockStatement') return;
  const arg = fn.node.params[0];
  if (arg?.type !== 'ObjectPattern' || arg.properties.some((a) =>
      a.type !== 'ObjectProperty' || a.computed || a.key.type !== 'Identifier')) return;
  const props = arg.properties;
  const fields = props.filter((a) => a.key.name === 'o');
  if (fields.length !== 1) return;
  const p = fields[0].value;
  const prop = p.type === 'AssignmentPattern' ? p.left : p;
  if (prop.type !== 'Identifier' || prop.name !== 'o' || !fn.scope.getBinding('o')?.constant) return;
  for (const s of fn.node.body.body) {
    if (s.type === 'VariableDeclaration' && s.kind === 'const') {
      // Only the kit's context reads and resulting primitive fields can
      // precede this guard. A helper needing further setup gets a full scene.
      if (s.declarations.length !== 1 || s.declarations[0].id.type !== 'Identifier') return;
      const {id, init} = s.declarations[0];
      const hook = (n, name) => n?.type === 'CallExpression' && !n.arguments.length &&
        n.callee.type === 'Identifier' && n.callee.name === name &&
        fn.scope.getBinding(name)?.path.node.init?.body?.callee?.name === 'useContext';
      const field = (n, name) => n?.type === 'MemberExpression' && !n.computed &&
        n.object.name === 'f' && n.property.name === name;
      if (id.name === 'f' && hook(init, 'useFrame')) continue;
      if (id.name === 'ink' && init?.operator === '??' && init.left?.type === 'OptionalMemberExpression' &&
          hook(init.left.object, 'useTheme') && !init.left.computed && init.left.property.name === 'ink' &&
          init.right?.type === 'MemberExpression' && !init.right.computed && init.right.object.name === 'K' &&
          ['ink', 'muted'].includes(init.right.property.name)) continue;
      if (id.name === 'tall' && init?.operator === '>' && field(init.left,'h') && field(init.right,'w') &&
          hook(fn.scope.getBinding('f')?.path.node.init,'useFrame')) continue;
      return;
    }
    const q = s.type === 'IfStatement' && !s.alternate && s.consequent.type === 'ReturnStatement' &&
      s.consequent.argument?.type === 'NullLiteral' ? s : s.type === 'ReturnStatement' &&
      s.argument?.type === 'ConditionalExpression' && s.argument.consequent.type === 'NullLiteral' ? s.argument : null;
    const test = q?.test;
    if (test?.type === 'BinaryExpression' && test.operator === '<=' && test.left.name === 'o' &&
        test.right.type === 'NumericLiteral' && test.right.value === .01) return true;
    return;
  }
};

export const displayText = (parsed, files, readsDisplay) => {
  const paths = new Map();
  const allowed = new Map(files.map((name) => [resolve(name), name]));
  const programs = new Map();
  const program = (filename) => {
    const name = resolve(filename);
    if (!allowed.has(name)) return;
    if (!programs.has(name)) {
      const ast = parsed.get(allowed.get(name))?.ast ?? require('@babel/parser').parse(readFileSync(filename, 'utf8'),
        {sourceType: 'module', plugins: ['jsx', 'typescript']}).program;
      const traverse = require('@babel/traverse').default;
      traverse({type: 'File', program: ast}, {
        Program(p) { programs.set(name, p); },
        ArrowFunctionExpression(p) { paths.set(p.node, p); },
      });
    }
    return programs.get(name);
  };

  const local = (binding) => {
    if (binding?.constant && binding.kind === 'const' && binding.path.isVariableDeclarator() &&
        binding.path.node.id.type === 'Identifier') return binding.path.get('init');
  };
  // A direct named import must resolve to the actual TS dependency and an
  // exported const, not just a spelling that resembles a known component.
  const component = (name, file) => {
    const b = name.scope.getBinding(name.node.name);
    // Babel treats live import bindings as non-constant. Check the actual
    // exported declaration and reject reassignment on either side.
    if (!b || b.constantViolations.length) return;
    if (b.path.isImportSpecifier()) {
      const decl = b.path.parentPath.node, mod = decl.source.value;
      if (!mod.startsWith('.') || decl.importKind === 'type' || b.path.node.importKind === 'type') return;
      const base = resolve(dirname(file), mod);
      const path = base + '.tsx';
      if (!allowed.has(path) || allowed.has(base + '.ts')) return;
      const target = local(program(path)?.scope.getBinding(b.path.node.imported.name));
      if (target?.findParent((p) => p.isExportNamedDeclaration())) return [target, path];
    } else if (b.scope.path.isProgram()) return [local(b), file];
  };
  const proven = new WeakMap();
  let budget;
  // Follow references of one destructured prop or local constant. Never infer
  // that the other props are safe. Cycles and excessive depth fail closed.
  const used = (b, fn, file) => {
    if (!b?.constant || !b.referenced || --budget < 0) return false;
    if (proven.has(b)) return proven.get(b);
    proven.set(b, false);
    const ok = b.referencePaths.every((p) => p.getFunctionParent() === fn && follows(p, fn, file));
    proven.set(b, ok);
    return ok;
  };
  const element = (el, prop, fn, file) => {
    if (!el.isJSXElement() || --budget < 0) return false;
    const tag = el.get('openingElement');
    const name = tag.get('name');
    if (!name.isJSXIdentifier() || tag.node.attributes.some((a) =>
      a.type !== 'JSXAttribute' || ['ref', 'children', 'dangerouslySetInnerHTML'].includes(a.name.name))) return false;
    if (host.test(name.node.name)) {
      if (prop !== 'children' && !axis.test(prop)) return false;
    } else {
      if (prop === 'children' && el.node.children.length !== 1) return false;
      const [helper, path] = component(name, file) ?? [];
      if (!helper?.isArrowFunctionExpression() || helper.node.async || helper.node.params.length !== 1 ||
          helper.node.params[0].type !== 'ObjectPattern' || readsDisplay(helper.node)) return false;
      // A second binding (including a computed alias) could pass the exact
      // same prop into an effect even when the first one only prints it.
      const fields = helper.node.params[0].properties;
      if (fields.some((a) => a.type !== 'ObjectProperty' || a.computed || a.key.type !== 'Identifier')) return false;
      const matches = fields.filter((a) => a.key.name === prop);
      if (matches.length !== 1) return false;
      const field = matches[0];
      if (field?.value.type !== 'Identifier' || !used(helper.scope.getBinding(field.value.name), helper, path)) return false;
    }
    return returned(el, fn, file);
  };
  const returned = (el, fn, file) => {
    const up = el.parentPath;
    if (up === fn && el.key === 'body') return true;
    if (up.isReturnStatement()) return up.getFunctionParent() === fn;
    if (up.isJSXElement()) return element(up, 'children', fn, file);
    if (up.isJSXFragment() || up.isJSXExpressionContainer() ||
        (up.isConditionalExpression() && el.key !== 'test') ||
        (up.isLogicalExpression() && el.key === 'right')) return returned(up, fn, file);
    return false;
  };
  const follows = (value, fn, file) => {
    const up = value.parentPath;
    if (up.isJSXExpressionContainer()) {
      const p = up.parentPath;
      if (p.isJSXAttribute()) return element(p.parentPath.parentPath, p.node.name.name, fn, file);
      return returned(up, fn, file);
    }
    if (up.isVariableDeclarator() && value.key === 'init' && up.node.id.type === 'Identifier' &&
        up.parentPath.node.kind === 'const') return used(up.scope.getBinding(up.node.id.name), fn, file);
    if (arithmetic(up) || (value.key === 'object' && length(up))) return follows(up, fn, file);
    if (up.isCallExpression() && value.listKey === 'arguments') {
      const c = up.node.callee;
      const limit = c.type === 'MemberExpression' && !c.computed && c.object.name === 'Math' &&
        ['min', 'max'].includes(c.property.name) && !up.scope.getBinding('Math');
      if (limit || (c.type === 'Identifier' && up.node.arguments.length === 1 &&
          measure(local(up.scope.getBinding(c.name))))) return follows(up, fn, file);
    }
    return false;
  };
  const overlay = (p, root, file) => {
    const fn = root.node;
    const ret = fn.body.body?.at(-1);
    if (ret?.type !== 'ReturnStatement' || p.node.start < ret.start || fn.params[0]?.type !== 'ObjectPattern' ||
        !fn.params[0].properties.some((a) => a.type === 'ObjectProperty' && !a.computed &&
          a.key.name === 't' && a.value.name === 't') || !root.scope.getBinding('t')?.constant ||
        root.scope.getBinding('console') || root.scope.getBinding('__clip')) return;
    let early = false;
    root.traverse({ReturnStatement(q) {
      if (q.getFunctionParent() === root && q.node !== ret) early = true;
    }});
    if (early) return;
    const parent = p.parentPath;
    if (!parent.isJSXElement()) return;
    const tag = parent.get('openingElement');
    const name = tag.get('name');
    const [helper, source] = component(name, file.filename) ?? [];
    if (!helper || resolve(source) !== resolve('src/kits/explainer.tsx') || !guarded(helper)) return;
    const attrs = tag.node.attributes.filter((a) => a.name?.name === 'o');
    if (attrs.length !== 1 || attrs[0].value?.type !== 'JSXExpressionContainer') return;
    const attr = attrs[0].value.expression;
    if (attr.type === 'JSXEmptyExpression') return;
    return {start: attr.start, end: attr.end, text: p.node};
  };
  return (file, fn, events = []) => {
    if (fn.type !== 'ArrowFunctionExpression' || fn.async) return [];
    program(file.filename);
    const root = paths.get(fn);
    if (!root) return [];
    const ranges = [];
    root.traverse({JSXText(p) {
      budget = 100;
      if (p.node.value.trim() && p.getFunctionParent() === root && returned(p, root, file.filename)) {
        ranges.push([p.node.start, p.node.end]);
        const item = overlay(p, root, file);
        if (item) events.push(item);
      }
    }});
    return ranges;
  };
};
