import { afterEach, describe, expect, test } from "bun:test";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { openDb } from "../src/db";
import { fakeEmbedder } from "../src/embed";
import { forget, forgetMemoryInScope, listMemories, remember, search } from "../src/memory";

function tempDb() {
  const dir = mkdtempSync(join(tmpdir(), "agent-office-"));
  return openDb(join(dir, "memory.db"));
}

describe("memory", () => {
  const dbs: ReturnType<typeof openDb>[] = [];
  afterEach(() => {
    for (const db of dbs) db.close();
    dbs.length = 0;
  });

  test("remember and FTS search", async () => {
    const db = tempDb();
    dbs.push(db);
    const embedder = fakeEmbedder();
    await remember(db, embedder, {
      content: "Use WAL mode for the sqlite database.",
      tags: ["sqlite", "convention"],
      source: "test",
    });
    await remember(db, embedder, {
      content: "Never commit .env files.",
      tags: ["secrets"],
    });

    const hits = await search(db, embedder, "sqlite WAL", 5, { project: "test" });
    expect(hits.length).toBeGreaterThan(0);
    expect(hits[0].content).toContain("WAL");
    expect(hits[0].tags).toContain("sqlite");
  });

  test("forget removes a memory", async () => {
    const db = tempDb();
    dbs.push(db);
    const embedder = fakeEmbedder();
    const row = await remember(db, embedder, { content: "temporary note" });
    expect(forget(db, row.id)).toBe(true);
    const hits = await search(db, embedder, "temporary note", 5, { project: "test" });
    expect(hits.length).toBe(0);
    expect(listMemories(db)).toHaveLength(0);
  });

  test("empty query returns recent memories", async () => {
    const db = tempDb();
    dbs.push(db);
    const embedder = fakeEmbedder();
    await remember(db, embedder, { content: "first", project: "test" });
    await remember(db, embedder, { content: "second", project: "test" });
    const hits = await search(db, embedder, "", 8, { project: "test" });
    expect(hits.map((h) => h.content)).toEqual(["second", "first"]);
  });

  test("rejects empty remember", async () => {
    const db = tempDb();
    dbs.push(db);
    await expect(remember(db, fakeEmbedder(), { content: "   " })).rejects.toThrow(
      "empty memory",
    );
  });

  test("forgetMemoryInScope enforces project scope, allows global, and lets unscoped callers clean legacy rows", async () => {
    const db = tempDb();
    dbs.push(db);
    const embedder = fakeEmbedder();
    const alpha = await remember(db, embedder, { content: "alpha fact", project: "/p/alpha" });
    const legacy = await remember(db, embedder, { content: "legacy null project" });
    const global = await remember(db, embedder, { content: "global fact", scope: "global", project: "/p/alpha" });

    expect(forgetMemoryInScope(db, alpha.id, "/p/beta").status).toBe("out_of_scope");
    expect(forgetMemoryInScope(db, alpha.id, null).status).toBe("out_of_scope");
    expect(forgetMemoryInScope(db, alpha.id, "/p/alpha").status).toBe("deleted");

    // Legacy null-project memory is refused inside a project and forgettable unscoped.
    expect(forgetMemoryInScope(db, legacy.id, "/p/alpha").status).toBe("out_of_scope");
    expect(forgetMemoryInScope(db, legacy.id, null).status).toBe("deleted");

    // Global memory is forgettable from any project or unscoped.
    expect(forgetMemoryInScope(db, global.id, "/p/beta").status).toBe("deleted");
    expect(forgetMemoryInScope(db, 999999, "/p/alpha").status).toBe("missing");
  });
});
