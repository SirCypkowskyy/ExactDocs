import type { Token } from "markdown-it";
import { md } from "../parse";

/* The document as a tree of tokens. */

export interface Node {
  key: number;
  token: Token;
  children: Node[];
}

/** Tokens to a tree. An admonition's body is parsed here too, once, with the rest of the document. */
export function tree(tokens: readonly Token[], count = { next: 0 }): Node[] {
  const root: Node[] = [];
  const stack: Node[][] = [root];
  for (const token of tokens) {
    if (token.nesting === -1) {
      stack.pop();
      continue;
    }
    const inner = token.children
      ? token.children
      : token.type === "admonition"
        ? md.parse(token.content, {})
        : [];
    const node: Node = { key: count.next++, token, children: [] };
    (stack.at(-1) ?? root).push(node);
    node.children = tree(inner, count);
    if (token.nesting === 1) stack.push(node.children);
  }
  return root;
}

/** The text of a subtree, for a table's name. */
export const textOf = (node: Node): string =>
  node.token.type === "text" || node.token.type === "code_inline"
    ? node.token.content
    : node.children.map(textOf).join("");
