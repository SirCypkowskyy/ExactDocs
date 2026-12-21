// The pinned TypeScript 7 CLI does not expose createProgram. The ts-compiler alias
// selects the existing 5.9 compiler API for parsing TS, TSX and import aliases.
import { mkdirSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { posix } from "node:path";
import ts from "ts-compiler";
import { shape } from "./architecture-shape.mjs";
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

function feature(file) {
  return file.match(/^src\/features\/([^/]+)\//)?.[1];
}

function area(path) {
  return feature(path) ? `features/${feature(path)}` : path.split("/")[1];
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
    const source = local(file.fileName);
    // TanStack names pathless route layouts with a leading underscore.
    const route = Object.hasOwn(policy.generated, source) && target.startsWith("src/routes/");
    if (
      !route &&
      area(source) !== area(target) &&
      target.split("/").some((part) => part.startsWith("_"))
    )
      add(node, "private-module", target);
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

/**
 * One `package-width` finding per directory under `src` with more source files directly in it
 * than the limit. Subdirectories, test files and the generated files do not count.
 */
function width(paths) {
  const folders = new Map();
  for (const path of paths) {
    if (!path.startsWith("src/") || !isSource(path) || Object.hasOwn(policy.generated, path))
      continue;
    const folder = posix.dirname(path);
    folders.set(folder, (folders.get(folder) ?? 0) + 1);
  }
  return [...folders]
    .filter(([, count]) => count > policy.limits.MAX_MODULES)
    .sort(([a], [b]) => a.localeCompare(b, "en"))
    .map(([folder, count]) => ({
      path: `web/${folder}`,
      line: 1,
      rule: "package-width",
      symbol: "modules",
      value: count,
    }));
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
    shape(file, path, add);
    modules[path] = { path: `web/${path}`, lines, ...dependencies(file, checker, files, add) };
  }
  diagnostics.push(...width(Object.keys(files)));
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

export function isSource(path) {
  return (
    /\.tsx?$/.test(path) && !/\.(test|spec)\.tsx?$/.test(path) && !policy.setupFiles.includes(path)
  );
}

if (import.meta.main) {
  const paths = readdirSync("src", { recursive: true })
    .map((path) => posix.join("src", path.replaceAll("\\", "/")))
    .filter(isSource);
  if (!paths.length) throw new Error("Missing web/src sources");
  const files = Object.fromEntries(paths.map((path) => [path, readFileSync(path, "utf8")]));
  mkdirSync("../reports", { recursive: true });
  writeFileSync("../reports/architecture-web.json", `${JSON.stringify(analyze(files), null, 2)}\n`);
}
