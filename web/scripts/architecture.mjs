// The pinned TypeScript 7 CLI does not expose createProgram. The ts-compiler alias
// selects the existing 5.9 compiler API for parsing TS, TSX and import aliases.
import { mkdirSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { posix } from "node:path";
import ts from "ts-compiler";
import policy from "./constants.json" with { type: "json" };

function local(path) {
  return path.replace(/^\//, "");
}

function programFor(files) {
  const options = {
    noLib: true,
    types: [],
    noEmit: true,
    moduleResolution: ts.ModuleResolutionKind.Bundler,
    module: ts.ModuleKind.ESNext,
    jsx: ts.JsxEmit.ReactJSX,
    baseUrl: "/",
    paths: { "@/*": ["src/*"] },
  };
  const host = ts.createCompilerHost(options);

  host.getCurrentDirectory = () => "/";
  host.directoryExists = () => true;
  host.fileExists = (path) => Object.hasOwn(files, local(path));
  host.readFile = (path) => files[local(path)];
  host.getSourceFile = (path) => {
    const key = local(path);
    if (!Object.hasOwn(files, key)) return undefined;
    return ts.createSourceFile(path, files[key], ts.ScriptTarget.Latest, true);
  };
  const program = ts.createProgram(
    Object.keys(files).map((key) => `/${key}`),
    options,
    host,
  );
  const errors = program.getSyntacticDiagnostics();
  if (errors.length) throw new Error(ts.formatDiagnostics(errors, host));
  return program;
}

function unwrap(node) {
  while (
    node &&
    (ts.isAsExpression(node) ||
      ts.isSatisfiesExpression(node) ||
      ts.isParenthesizedExpression(node) ||
      ts.isTypeAssertionExpression(node))
  )
    node = node.expression;
  return node;
}

function fixed(input) {
  const node = unwrap(input);
  if (!node) return false;
  if (
    ts.isLiteralExpression(node) ||
    [ts.SyntaxKind.TrueKeyword, ts.SyntaxKind.FalseKeyword, ts.SyntaxKind.NullKeyword].includes(
      node.kind,
    )
  )
    return true;
  if (ts.isPrefixUnaryExpression(node)) return fixed(node.operand);
  if (ts.isBinaryExpression(node)) return fixed(node.left) && fixed(node.right);
  if (ts.isTemplateExpression(node))
    return node.templateSpans.every((span) => fixed(span.expression));
  if (ts.isArrayLiteralExpression(node)) return node.elements.every(fixed);
  if (ts.isObjectLiteralExpression(node))
    return node.properties.every(
      (prop) =>
        ts.isPropertyAssignment(prop) &&
        !ts.isComputedPropertyName(prop.name) &&
        fixed(prop.initializer),
    );
  return (
    ts.isCallExpression(node) &&
    node.expression.getText() === "Object.freeze" &&
    node.arguments.length === 1 &&
    fixed(node.arguments[0])
  );
}

function shape(file, add) {
  const classes = [];
  const helpers = [];
  const constants = /(^|\/)constants(\/|\.tsx?$)/.test(local(file.fileName));
  function visit(node, nested = false) {
    if (ts.isClassLike(node)) {
      if (nested) add(node, "nested-class", node.name?.text ?? "<anonymous>");
      else classes.push(node);
    }
    if (!constants && ts.isEnumDeclaration(node)) add(node, "misplaced-constant", node.name.text);
    if (
      !constants &&
      ts.isPropertyDeclaration(node) &&
      node.initializer &&
      node.modifiers?.some((m) => m.kind === ts.SyntaxKind.StaticKeyword) &&
      (/^_*[A-Z][A-Z0-9_]*$/.test(node.name.getText()) ||
        (node.modifiers.some((m) => m.kind === ts.SyntaxKind.ReadonlyKeyword) &&
          fixed(node.initializer)))
    ) {
      add(
        node,
        "misplaced-constant",
        [node.parent.name?.text ?? "<anonymous>", node.name.getText()].join("."),
      );
    }
    if (!nested && ts.isFunctionDeclaration(node)) helpers.push(node);
    if (!nested && ts.isVariableDeclaration(node) && ts.isIdentifier(node.name)) {
      const value = unwrap(node.initializer);
      if (value && (ts.isArrowFunction(value) || ts.isFunctionExpression(value)))
        helpers.push(node);
      else if (value && !ts.isClassExpression(value) && !constants) {
        const empty = ts.isObjectLiteralExpression(value)
          ? !value.properties.length
          : ts.isArrayLiteralExpression(value) && !value.elements.length;
        if (
          (!empty && /^_*[A-Z][A-Z0-9_]*$/.test(node.name.text)) ||
          (Boolean(node.parent.flags & ts.NodeFlags.Const) && !empty && fixed(value))
        )
          add(node, "misplaced-constant", node.name.text);
      }
    }
    ts.forEachChild(node, (child) =>
      visit(child, nested || ts.isClassLike(node) || ts.isFunctionLike(node)),
    );
  }
  visit(file);
  for (const node of classes.slice(1)) add(node, "extra-class", node.name?.text ?? "<anonymous>");
  if (classes.length)
    for (const node of helpers) add(node, "class-helper", node.name?.text ?? "default");
  if (constants)
    for (const node of [...classes, ...helpers])
      add(node, "declaration-in-interface", node.name?.text ?? "default");
}

function feature(file) {
  return file.match(/^src\/features\/([^/]+)\//)?.[1];
}

function dependencies(file, checker, files, add) {
  const direct = new Set();
  const resolved = new Set();
  function record(node, specifier, bindings) {
    const target = local(
      checker.getSymbolAtLocation(specifier)?.declarations?.[0]?.getSourceFile().fileName ?? "",
    );
    if (!target || !Object.hasOwn(files, target)) return;
    direct.add(target);
    const destination = feature(target);
    if (destination && feature(local(file.fileName)) !== destination) {
      if (feature(local(file.fileName))) add(node, "feature-peer", target);
      if (!/^src\/features\/[^/]+\/index\.tsx?$/.test(target))
        add(node, "feature-interface", target);
    }
    const parts = target.split("/");
    for (let i = 1; i < parts.length; i++) {
      if (
        parts[i].startsWith("_") &&
        // TanStack names pathless route layouts with a leading underscore.
        !(
          Object.hasOwn(policy.generated, local(file.fileName)) && target.startsWith("src/routes/")
        ) &&
        !local(file.fileName).startsWith(`${parts.slice(0, i).join("/")}/`)
      ) {
        add(node, "private-module", target);
        break;
      }
    }
    if (!bindings.length) resolved.add(target);
    for (const binding of bindings) {
      const imported = binding.propertyName ?? binding.name;
      if (imported.text.startsWith("_")) add(imported, "private-symbol", imported.text);
      const symbol = checker.getSymbolAtLocation(binding.name);
      const actual =
        symbol && symbol.flags & ts.SymbolFlags.Alias ? checker.getAliasedSymbol(symbol) : symbol;
      const owner = local(actual?.declarations?.[0]?.getSourceFile().fileName ?? "");
      resolved.add(owner && Object.hasOwn(files, owner) ? owner : target);
    }
  }
  function visit(node) {
    if (ts.isPropertyAccessExpression(node) && ts.isIdentifier(node.expression)) {
      const namespace = checker.getSymbolAtLocation(node.expression);
      if (namespace?.declarations?.some(ts.isNamespaceImport)) {
        const member = checker.getSymbolAtLocation(node.name);
        const actual =
          member && member.flags & ts.SymbolFlags.Alias ? checker.getAliasedSymbol(member) : member;
        const owner = local(actual?.declarations?.[0]?.getSourceFile().fileName ?? "");
        if (Object.hasOwn(files, owner)) {
          resolved.add(owner);
          if (node.name.text.startsWith("_")) add(node.name, "private-symbol", node.name.text);
        }
      }
    }
    if (ts.isImportDeclaration(node) || ts.isExportDeclaration(node)) {
      const clause = ts.isImportDeclaration(node)
        ? node.importClause?.namedBindings
        : node.exportClause;
      const entries = [...(clause?.elements ?? [])];
      if (ts.isImportDeclaration(node) && node.importClause?.name) entries.push(node.importClause);
      if (node.moduleSpecifier) record(node, node.moduleSpecifier, entries);
      if (ts.isExportDeclaration(node) && !clause)
        add(node, "wildcard-import", node.moduleSpecifier?.text ?? "*");
    }
    if (ts.isCallExpression(node) && node.expression.kind === ts.SyntaxKind.ImportKeyword) {
      if (node.arguments.length && ts.isStringLiteral(node.arguments[0]))
        record(node, node.arguments[0], []);
      else add(node, "dynamic-import", "import");
    }
    ts.forEachChild(node, visit);
  }
  visit(file);
  return { direct: [...direct].sort(), resolved: [...resolved].sort() };
}

export function analyze(files) {
  const program = programFor(files);
  const checker = program.getTypeChecker();
  const modules = {};
  const diagnostics = [];
  const signals = [];
  for (const [path, text] of Object.entries(files).sort(([a], [b]) => a.localeCompare(b, "en"))) {
    const file = program.getSourceFile(`/${path}`);
    if (!file) throw new Error(path);
    const add = (node, rule, symbol) =>
      diagnostics.push({
        path: `web/${path}`,
        line: 1 + file.getLineAndCharacterOfPosition(node.getStart(file)).line,
        rule,
        symbol,
        value: 1,
      });
    const lines = text.split("\n").length - Number(!text || text.endsWith("\n"));
    if (lines > policy.limits.MAX_LINES && !Object.hasOwn(policy.generated, path))
      diagnostics.push({
        path: `web/${path}`,
        line: policy.limits.MAX_LINES + 1,
        rule: "module-size",
        symbol: "lines",
        value: lines,
      });
    shape(file, add);
    modules[path] = { path: `web/${path}`, lines, ...dependencies(file, checker, files, add) };
  }
  for (const graph of ["direct", "resolved"]) {
    for (const [path, row] of Object.entries(modules)) {
      row[`${graph}_in`] = Object.values(modules).filter((other) =>
        other[graph].includes(path),
      ).length;
      row[`${graph}_out`] = row[graph].length;
      for (const [side, limit] of [
        ["in", policy.limits.MAX_IN],
        ["out", policy.limits.MAX_OUT],
      ]) {
        const value = row[`${graph}_${side}`];
        if (value > limit)
          signals.push({ path: row.path, line: 1, rule: `fan-${side}`, symbol: graph, value });
      }
    }
  }
  const domains = {};
  const area = (path) => (feature(path) ? `features/${feature(path)}` : path.split("/")[1]);
  for (const [path, row] of Object.entries(modules)) {
    const from = area(path);
    domains[from] ??= { imports: [], in: 0, out: 0 };
    const group = domains[from];
    for (const to of row.direct.map(area)) {
      if (to !== from && !group.imports.includes(to)) group.imports.push(to);
    }
  }
  for (const group of Object.values(domains)) {
    group.imports.sort();
    group.out = group.imports.length;
    for (const target of group.imports) domains[target].in++;
  }
  return { modules, domains, diagnostics, signals };
}

if (import.meta.main) {
  const paths = readdirSync("src", { recursive: true })
    .map((path) => posix.join("src", path.replaceAll("\\", "/")))
    .filter(
      (path) =>
        /\.tsx?$/.test(path) && !/(^|\/)(__tests__|tests?)\/|\.(test|spec)\.tsx?$/.test(path),
    );
  if (!paths.length) throw new Error("Missing web/src sources");
  const files = Object.fromEntries(paths.map((path) => [path, readFileSync(path, "utf8")]));
  mkdirSync("../reports", { recursive: true });
  writeFileSync("../reports/architecture-web.json", `${JSON.stringify(analyze(files), null, 2)}\n`);
}
