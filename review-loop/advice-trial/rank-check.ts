// Post-hoc check of the explanation for case 22. Keep the same length
// per row and move "tags" between the two columns, changing column averages.
import { Database } from "bun:sqlite";
import assert from "node:assert/strict";

const db = new Database(":memory:");
db.exec("CREATE VIRTUAL TABLE f USING fts5(content,tags,tokenize='porter unicode61')");
function rank(rows: string[][]) {
  db.run("DELETE FROM f");
  for (const [text, tags] of rows) db.run("INSERT INTO f VALUES (?,?)", [text, tags]);
  return db.query("SELECT rowid, rank FROM f WHERE f MATCH ? ORDER BY rank").all("tags");
}
const original = rank([["release", '["tags"]'], ["tags", "[]"], ["draft", "[]"]]);
const moved = rank([["release tags", "[]"], ["tags", "[]"], ["draft", "[]"]]);
assert.deepEqual(original, moved);
console.log({ original, moved });
db.close();
