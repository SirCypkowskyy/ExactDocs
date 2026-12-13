import ts from "ts-compiler";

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

export function shape(file, path, add) {
  const classes = [];
  const helpers = [];
  const constants =
    /(^|\/)constants(\/|\.tsx?$)/.test(path) || path.startsWith("src/shared/config/");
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
