// Can a scene start on a new tab without depending on earlier renders?
// Unknown writes block reuse. A fully reset scratch vector is a special
// case, restricted to display-only changes in the caller.
import {createRequire} from 'node:module';
import {dirname, resolve} from 'node:path';

export const visit = (node, fn, parent) => {
  if (!node || typeof node !== 'object') return;
  if (Array.isArray(node)) return node.forEach((n) => visit(n, fn, parent));
  if (!node.type) return;
  fn(node, parent);
  for (const child of Object.values(node)) visit(child, fn, node);
};
export const key = (node) => node?.name ?? node?.value;

// A ref or observer can relay display text to the next scene.
// Creating a detached canvas for a texture doesn't read the scene.
export const readsDisplay = (ast) => {
  let reads = false;
  const detached = new Set();
  visit(ast, (n, parent) => {
    const c = n.callee;
    if (n.type === 'CallExpression' && c.type === 'MemberExpression' && !c.computed &&
        c.object.name === 'document' && c.property.name === 'createElement' &&
        n.arguments.length === 1 && n.arguments[0].value === 'canvas') {
      detached.add(c.object);
      detached.add(c.property);
    }
    if (n.type === 'JSXAttribute' && n.name.name === 'ref') reads = true;
    // Absolute time and unseeded random numbers vary between render tabs.
    if (n.type === 'NewExpression' && n.callee.name === 'Date' && !n.arguments.length ||
        n.type === 'CallExpression' && n.callee.name === 'Date' ||
        /^(?:Optional)?MemberExpression$/.test(n.type) &&
          (n.object.name === 'Math' && key(n.property) === 'random' ||
           n.object.name === 'Date' && key(n.property) === 'now')) reads = true;
    // A screen asset e.g. art.window has no relation to the window global.
    if (n.name === 'window' && !parent?.computed &&
        (parent?.property === n || parent?.type === 'ObjectProperty' && parent.key === n && !parent.shorthand)) return;
    if (n.type === 'Identifier' && !detached.has(n) &&
        /^(?:document|window|MutationObserver|ResizeObserver|ownerDocument|useRef|useEffect|useLayoutEffect|useInsertionEffect|globalThis|location|querySelector|createElement|cloneElement|performance|crypto|requestAnimationFrame|setTimeout|setInterval)$/.test(n.name)) reads = true;
  });
  return reads;
};

const mutators = new Set(['push', 'pop', 'splice', 'shift', 'unshift', 'sort', 'reverse', 'fill',
  'copyWithin', 'add', 'set', 'delete', 'clear', 'setItem', 'removeItem']);
// An alias of Object or Reflect can write through the first argument.
const propertyWriters = new Set(['setPrototypeOf', 'assign', 'defineProperty', 'defineProperties', 'deleteProperty']);
const writesToFirstArg = (callee, name) => propertyWriters.has(name) ||
  callee.object.name === 'Reflect' && name === 'set';
// A synchronous array callback belongs to the surrounding calculation.
// This handles top-level timeline setup and per-render accumulators, while
// keeping returned callbacks and state captured by another scene out.
const iterators = new Set(['forEach', 'map', 'flatMap', 'reduce', 'reduceRight', 'filter', 'some', 'every']);
const writeOwner = (p, bindingOwner) => {
  let owner = p.getFunctionParent();
  while (owner && owner !== bindingOwner) {
    const call = owner.parentPath.node;
    if (owner.node.async || owner.node.generator) break;
    if (call.type === 'VariableDeclarator' && call.id.type === 'Identifier') {
      const local = owner.parentPath.scope.getBinding(call.id.name);
      // A helper declared in an outer calculation can fill its own caller's
      // array. Returning it or passing it to someone else can retain that array.
      if (!bindingOwner || !local?.constant || !local.referencePaths.every((r) =>
        r.key === 'callee' && r.parentPath.isCallExpression() &&
        [owner, bindingOwner].includes(r.getFunctionParent()))) break;
      owner = owner.getFunctionParent();
      continue;
    }
    if (call.type !== 'CallExpression' ||
        call.callee.type !== 'MemberExpression' || call.callee.computed) break;
    const {object, property} = call.callee;
    if (object.name === 'Array' && property.name === 'from' && !owner.parentPath.scope.getBinding('Array')) {
      if (call.arguments[1] !== owner.node) break;
    } else if (call.arguments[0] !== owner.node || !iterators.has(property.name)) break;
    owner = owner.getFunctionParent();
  }
  return owner;
};
// An inline React.FC type describes the value of a destructured component
// prop. Treat only actual primitive fields as data instead of method aliases.
const propType = (fn, field) => {
  const id = fn?.parentPath?.node.id;
  const type = id?.typeAnnotation?.typeAnnotation;
  if (fn?.node.type !== 'ArrowFunctionExpression' || fn.node.params.length !== 1 ||
      fn.node.params[0].type !== 'ObjectPattern' || type?.type !== 'TSTypeReference' ||
      type.typeName.left?.name !== 'React' || type.typeName.right?.name !== 'FC') return;
  const props = type.typeParameters?.params[0] ?? type.typeArguments?.params[0];
  const types = props?.type === 'TSIntersectionType' ? props.types : [props];
  const match = types.flatMap((t) => t?.type === 'TSTypeLiteral' ? t.members : [])
    .filter((p) => !p.computed && p.key?.name === field);
  if (match.length === 1) return match[0].typeAnnotation?.typeAnnotation?.type;
};
// Only literal allocations and unshadowed built-ins prove a fresh array.
// A declared T[] can override slice or map to return shared state.
const fromBuiltin = (call, scope) => call?.type === 'CallExpression' &&
  call.callee.type === 'MemberExpression' && !call.callee.computed &&
  call.callee.object.name === 'Array' && call.callee.property.name === 'from' && !scope.getBinding('Array');
// A constant may identify an existing array for slice/map. It is never a
// new allocation by itself. Reject aliases and direct method overrides.
const knownArray = (node, scope, depth) => {
  if (node.type !== 'Identifier') return freshArray(node, scope, depth);
  const ref = scope.getBinding(node.name);
  return ref?.constant && ref.path.isVariableDeclarator() && ref.path.node.id.type === 'Identifier' &&
    ref.referencePaths.every((use) => {
      const access = use.parentPath;
      if (use.key !== 'object' || !access.isMemberExpression()) return false;
      const parent = access.parentPath;
      if (parent.isAssignmentExpression() && access.key === 'left' || parent.isUpdateExpression() ||
          parent.isUnaryExpression({operator: 'delete'})) return false;
      return access.node.computed || access.node.property.name === 'length' ||
        parent.isCallExpression() && access.key === 'callee';
    }) && freshArray(ref.path.node.init, ref.path.scope, depth);
};
const freshArray = (n, scope, depth = 0) => {
  if (!scope || depth > 8) return false;
  if (n?.type === 'ArrayExpression') return true;
  if (n?.type !== 'CallExpression') return false;
  const c = n.callee;
  if (c.type === 'Identifier') {
    const binding = scope.getBinding(c.name);
    if (c.name === 'Array' && !binding) return true;
    const fn = binding?.path.node.init;
    // A captured identifier can refer to a persistent array across calls.
    return binding?.constant && fn?.type === 'ArrowFunctionExpression' && !fn.async &&
      (fn.body.type === 'ArrayExpression' || fromBuiltin(fn.body, binding.path.get('init').scope));
  }
  if (fromBuiltin(n, scope)) return true;
  if (c.type !== 'MemberExpression' || c.computed) return false;
  // fill returns its receiver. Only a direct constructor result is new.
  if (c.property.name === 'fill') return (c.object.type === 'NewExpression' || c.object.type === 'CallExpression') &&
    c.object.callee.name === 'Array' && !scope.getBinding('Array');
  return ['map', 'flatMap', 'filter', 'slice', 'concat', 'toSorted', 'toReversed'].includes(c.property.name) &&
    knownArray(c.object, scope, depth + 1);
};
const collection = (node, scope) => node?.type === 'NewExpression' &&
  node.callee.type === 'Identifier' && ['Array', 'Map', 'Set'].includes(node.callee.name) &&
  !scope.getBinding(node.callee.name);
// THREE.Vector3.set keeps the previous Z when its third argument is
// undefined, including an out-of-range read from a number[].
const depthDefined = (arg, fn, file) => {
  if (arg.type === 'NumericLiteral') return true;
  if (arg.type !== 'MemberExpression' || arg.object.type !== 'Identifier' ||
      !arg.computed || arg.property.type !== 'NumericLiteral' || arg.property.value !== 2) return false;
  const point = fn.scope.getBinding(arg.object.name);
  if (!point?.constant || point.kind !== 'param' || point.scope !== fn.scope ||
      point.path.node.optional || !point.path.isIdentifier()) return false;
  const type = point.path.node.typeAnnotation?.typeAnnotation;
  if (type?.type === 'TSTupleType') return type.elementTypes[2]?.type === 'TSNumberKeyword';
  if (!file || type?.type !== 'TSTypeReference' || type.typeName.type !== 'Identifier') return false;
  const ref = fn.scope.getBinding(type.typeName.name)?.path;
  return ref?.isImportSpecifier() && ref.node.imported.name === 'V3' &&
    resolve(dirname(file), ref.parent.source.value) === resolve('src/kits/explainer');
};
// Some 3D projections reuse a vector to avoid allocations. Only treat it
// as scratch space when every read follows a complete reset in the same
// synchronous calculation. The value must never escape that calculation.
const scratch3D = (binding, file) => {
  const init = binding?.path.node.init;
  if (!binding?.constant || !binding.scope.path.isProgram() || init?.type !== 'NewExpression' ||
      init.callee.type !== 'MemberExpression' || init.callee.computed ||
      init.callee.object.type !== 'Identifier') return false;
  const lib = binding.scope.getBinding(init.callee.object.name);
  const kind = init.callee.property.name;
  if (!lib?.path.isImportNamespaceSpecifier() || lib.path.parent.source.value !== 'three' ||
      !['Vector3', 'Euler', 'Quaternion', 'Color'].includes(kind)) return false;
  const reset = new Set();
  for (const use of binding.referencePaths) {
    const member = use.parentPath;
    const fn = use.getFunctionParent();
    if (!fn || fn.node.async || fn.node.generator || !member.isMemberExpression() ||
        use.key !== 'object' || member.node.computed) return false;
    const name = member.node.property.name;
    if (kind === 'Color') {
      if (name !== 'clone' || !member.parentPath.isCallExpression() || member.key !== 'callee' ||
          member.parentPath.node.arguments.length) return false;
      continue;
    }
    if (kind === 'Quaternion') {
      // setFromAxisAngle sets all four coordinates before multiplication.
      // No retained reads, callbacks or incremental rotations are allowed.
      const call = member.parentPath, into = call.parentPath;
      if (name !== 'setFromAxisAngle' || !call.isCallExpression() || member.key !== 'callee' ||
          !into.isCallExpression() || into.node.callee.object?.type !== 'CallExpression' ||
          into.node.callee.computed || into.node.callee.property?.name !== 'multiply' ||
          into.node.arguments[0] !== call.node || into.node.arguments.length !== 1) return false;
      continue;
    }
    if (name === 'set') {
      const call = member.parentPath;
      if (!call.isCallExpression() || member.key !== 'callee' ||
          call.node.arguments.length !== 3 || call.node.arguments.some((a) => a.type === 'SpreadElement')) return false;
      if (kind === 'Euler') {
        const parent = call.parentPath;
        if (!parent.isCallExpression() || parent.node.callee.property?.name !== 'applyEuler' ||
            parent.node.arguments[0] !== call.node || !parent.parentPath.isExpressionStatement()) return false;
        continue;
      }
      if (!depthDefined(call.node.arguments[2], fn, file)) return false;
      const chain = call.parentPath;
      if (!chain.isMemberExpression() || chain.node.computed ||
          !['applyEuler', 'applyQuaternion'].includes(chain.node.property.name) ||
          !chain.parentPath.isCallExpression() || chain.key !== 'callee') return false;
      const statement = chain.parentPath.parentPath;
      if (!statement.isExpressionStatement() || statement.parent !== fn.node.body || statement.key !== 0) return false;
      reset.add(fn);
    } else if (kind !== 'Vector3' || !['x', 'y', 'z'].includes(name) || !reset.has(fn) ||
               !use.findParent((p) => p.isReturnStatement() && p.parent === fn.node.body && p.key === 1)) return false;
  }
  return true;
};

export const stateRisk = (ast, file) => {
  // Building Babel scopes is the slow part. Most scenes contain no writes.
  let writes = false, indirect = false;
  const calls = new Set();
  const propReads = new Set();
  visit(ast, (n, parent) => {
    if (n.type === 'VariableDeclarator' && n.init?.type === 'NewExpression') writes = true;
    if (['AssignmentExpression', 'UpdateExpression', 'ForInStatement', 'ForOfStatement'].includes(n.type) ||
        n.type === 'UnaryExpression' && n.operator === 'delete') writes = true;
    // An extracted method can be invoked with a different receiver.
    // Unknown targets block reuse, including bind/call/apply.
    if (n.type === 'ObjectPattern') for (const p of n.properties) {
      const name = key(p.key);
      if (!p.computed && mutators.has(name) && parent?.type === 'ArrowFunctionExpression' &&
          parent.params[0] === n) {propReads.add(p); continue;}
      if (p.computed || mutators.has(name) || propertyWriters.has(name))
        indirect = true;
    }
    if (['MemberExpression', 'OptionalMemberExpression'].includes(n.type) && !calls.has(n) &&
        (mutators.has(key(n.property)) || writesToFirstArg(n, key(n.property)))) {
      // Chapter scene names can be verbs ("shift", "reverse", etc.).
      // Scene table accesses are independently checked against the script.
      const chapter = n.object?.property?.name === 'scenes' && parent?.type === 'ObjectProperty';
      if (!chapter && !['JSXExpressionContainer', 'BinaryExpression'].includes(parent?.type)) indirect = true;
    }
    const c = n.callee;
    if (!['MemberExpression', 'OptionalMemberExpression'].includes(c?.type)) return;
    calls.add(c);
    if (c.computed && c.property.type !== 'StringLiteral') indirect = true;
    const name = key(c.property);
    if (mutators.has(name) || writesToFirstArg(c, name)) writes = true;
  });
  if (indirect) return 'shared';
  if (!writes && !propReads.size) return 'none';
  let risk = 'none';
  const traverse = createRequire(import.meta.url)('@babel/traverse').default;
  const check = (path, target, member = false) => {
    if (target?.type === 'ArrayPattern') {
      for (const item of target.elements) if (item) check(path, item);
      return;
    }
    let obj = target;
    while (obj?.type === 'MemberExpression' || obj?.type === 'OptionalMemberExpression') obj = obj.object;
    if (member && obj === target && obj?.type !== 'Identifier' &&
        (freshArray(obj, path.scope) || collection(obj, path.scope))) return;
    const ref = obj?.type === 'Identifier' && path.scope.getBinding(obj.name);
    const bindingOwner = ref && ref.path.getFunctionParent();
    const owner = writeOwner(path, bindingOwner);
    // Series commonly annotate a JSON screen catalog once at module
    // initialization. The whole initializer remains in the global key.
    if (!path.getFunctionParent() && ref && ref.kind !== 'module') return;
    if (!owner && !ref && member && target?.type === 'CallExpression') return;
    if (ref && bindingOwner === owner && ref.kind !== 'module') {
      if (!member && target === obj) return;
      // A local alias of a module array or a captured prop is still shared.
      const init = ref.path.node.init;
      // A nested property may alias an external object even when its
      // container is fresh. Only a direct write is independent.
      const direct = member ? obj === target : target?.object === obj;
      if (direct && ref.constant && ref.path.node.id?.type === 'Identifier' &&
          (['ArrayExpression', 'ObjectExpression'].includes(init?.type) || collection(init, ref.path.scope) ||
            init?.type === 'CallExpression' && freshArray(init, ref.path.scope))) return;
    }
    // Changing only a label is insufficient if a different part of the
    // same scene draws differently when started on a fresh rendering tab.
    if (ref && member && target === obj && scratch3D(ref, file)) {
      risk = 'display';
      return;
    }
    risk = 'shared';
    path.stop();
  };
  traverse({type: 'File', program: ast}, {
    VariableDeclarator(p) {
      // Methods on an object shared by multiple frames can carry state even
      // when their names aren't array mutators (e.g. Quaternion.multiply).
      const {init, id} = p.node;
      if (p.getFunctionParent() || init?.type !== 'NewExpression' || id.type !== 'Identifier' ||
          collection(init, p.scope)) return;
      const b = p.scope.getBinding(id.name);
      if (!b) return;
      const called = b.referencePaths.some((ref) => {
        const parent = ref.parentPath;
        if (parent.isVariableDeclarator() || parent.isAssignmentExpression()) return true;
        if (ref.key !== 'object' || !['MemberExpression', 'OptionalMemberExpression'].includes(parent.type)) return false;
        return parent.key === 'callee' || parent.parentPath.isVariableDeclarator();
      });
      if (!called) return;
      risk = scratch3D(b, file) ? 'display' : 'shared';
      if (risk === 'shared') p.stop();
    },
    ObjectProperty(p) {
      if (!propReads.has(p.node)) return;
      const fn = p.getFunctionParent();
      const type = propType(fn, p.node.key.name);
      if (!['TSNumberKeyword', 'TSStringKeyword', 'TSBooleanKeyword'].includes(type)) {
        risk = 'shared';
        p.stop();
      }
    },
    'AssignmentExpression|UpdateExpression'(p) {check(p, p.node.left ?? p.node.argument);},
    UnaryExpression(p) {if (p.node.operator === 'delete') check(p, p.node.argument);},
    'ForInStatement|ForOfStatement'(p) {if (p.node.left.type !== 'VariableDeclaration') check(p, p.node.left);},
    'CallExpression|OptionalCallExpression'(p) {
      const c = p.node.callee;
      if (!['MemberExpression', 'OptionalMemberExpression'].includes(c.type)) return;
      const name = key(c.property);
      if (writesToFirstArg(c, name)) check(p, p.node.arguments[0], true);
      else if (mutators.has(name)) check(p, c.object, true);
    },
  });
  return risk;
};
