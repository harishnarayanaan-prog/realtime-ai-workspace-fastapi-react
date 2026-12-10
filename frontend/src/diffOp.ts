import type { TextOperation } from "./types";

export interface LocalOpInput {
  op_type: "insert" | "delete";
  pos: number;
  text?: string;
  length?: number;
}

/**
 * Compute minimal delete/insert operations transforming `prev` into `next`.
 */
export function computeTextDiff(prev: string, next: string): LocalOpInput[] {
  if (prev === next) {
    return [];
  }

  let prefix = 0;
  const minLen = Math.min(prev.length, next.length);
  while (prefix < minLen && prev[prefix] === next[prefix]) {
    prefix += 1;
  }

  let prevEnd = prev.length;
  let nextEnd = next.length;
  while (prevEnd > prefix && nextEnd > prefix && prev[prevEnd - 1] === next[nextEnd - 1]) {
    prevEnd -= 1;
    nextEnd -= 1;
  }

  const ops: LocalOpInput[] = [];
  const deletedLen = prevEnd - prefix;
  if (deletedLen > 0) {
    ops.push({ op_type: "delete", pos: prefix, length: deletedLen });
  }
  const insertedText = next.slice(prefix, nextEnd);
  if (insertedText.length > 0) {
    ops.push({ op_type: "insert", pos: prefix, text: insertedText });
  }
  return ops;
}

/**
 * Apply a server-acknowledged TextOperation to local document text.
 */
export function applyTextOp(content: string, op: Pick<TextOperation, "op_type" | "pos" | "text" | "length">): string {
  const pos = Math.max(0, Math.min(op.pos, content.length));
  if (op.op_type === "insert") {
    return content.slice(0, pos) + (op.text ?? "") + content.slice(pos);
  }
  const end = Math.min(pos + (op.length ?? 0), content.length);
  return content.slice(0, pos) + content.slice(end);
}
