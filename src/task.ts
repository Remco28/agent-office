import { clampLimit } from "./db";
import type { SearchResult } from "./memory";
import { MODEL_NAME } from "./paths";

const TASK_CHARS = 1500;
const TASK_HITS = 3;

// MiniLM's word-only matches had a much longer tail than its meaning matches.
// This lower bar only applies with word evidence. See docs/retrieval-floor.md.
const WORD_FLOOR = MODEL_NAME === "all-MiniLM-L6-v2" ? 0.20 : -Infinity;

/** Preserve punctuation that FTS splits, including flag prefixes and paths. */
export function identifiers(text: string): Set<string> {
  const tokens = text.match(/(?<![./-])[./-]*[\p{L}\p{N}_]+(?:[./-]+[\p{L}\p{N}_]+)*/gu) ?? [];
  return new Set(tokens.filter(t => /[._/-]|[a-z][A-Z]|^[A-Z]{2,}\d*$/.test(t)));
}

export function compactTask(
  result: SearchResult,
  limit: number,
  literals: Set<number>,
  embedded: number,
) {
  const cap = clampLimit(limit, TASK_HITS, TASK_HITS);
  const hits = [];
  const seen = new Set<string>();
  let remaining = TASK_CHARS;
  let skipped: number | null = null;
  for (const hit of result.hits) {
    const exact = literals.has(hit.id);
    if (!exact && hit.via === "fts" && hit.similarity !== null && hit.similarity < WORD_FLOOR) continue;
    if (seen.has(hit.content)) continue;
    seen.add(hit.content);
    if (hit.content.length > remaining) {
      skipped ??= hit.id;
      continue;
    }
    remaining -= hit.content.length;
    const { id, content, author, created_at, scope, via, similarity } = hit;
    hits.push({ id, content, author, created_at, scope, via: exact ? "identifier" : via, similarity });
    if (hits.length === cap) break;
  }
  const notes: string[] = [];
  if (embedded < result.searched) {
    notes.push(embedded ? "Some memories have only word matching." : "Word matching only. Check office status.");
  }
  if (skipped !== null) notes.push(`#${skipped} exceeded the remaining space. Use office search for fuller results.`);
  if (!hits.length && skipped === null) notes.push(result.searched ? "No task match. Try office search for broader results." : "No memories in scope.");
  return { ...result, hits, note: notes.join(" ") || null };
}
