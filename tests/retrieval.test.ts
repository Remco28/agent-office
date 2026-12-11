import { afterEach, describe, expect, test } from "bun:test";
import { remember, searchDetailed, taskContext } from "../src/memory";
import { groupedEmbedder, tempDb } from "./helpers";

describe("retrieval", () => {
  const dbs: ReturnType<typeof tempDb>[] = [];
  afterEach(() => {
    for (const db of dbs) db.close();
    dbs.length = 0;
  });

  async function seeded() {
    const db = tempDb();
    dbs.push(db);
    const embedder = groupedEmbedder();
    await remember(db, embedder, { content: "deploy notes for the release", project: "alpha" });
    await remember(db, embedder, { content: "organize the photo albums", project: "alpha" });
    return { db, embedder };
  }

  test("a meaning-only match clears the floor", async () => {
    const { db, embedder } = await seeded();
    // "ship it" never appears in the text; it only points at the same idea
    const result = await searchDetailed(db, embedder, "ship it", 8, { project: "alpha" });
    expect(result.hits.map((h) => h.content)).toEqual(["deploy notes for the release"]);
    expect(result.hits[0].via).toBe("vector");
    expect(result.hits[0].similarity).toBe(1);
  });

  test("a question with no answer returns nothing, not near misses", async () => {
    const { db, embedder } = await seeded();
    const result = await searchDetailed(db, embedder, "quantum kumquat", 8, { project: "alpha" });
    expect(result.hits).toEqual([]);
    expect(result.searched).toBe(2);
  });

  test("a question of only function words returns nothing", async () => {
    const { db, embedder } = await seeded();
    const result = await searchDetailed(db, embedder, "the and for", 8, { project: "alpha" });
    expect(result.hits).toEqual([]);
  });

  test("word evidence survives the floor", async () => {
    const { db, embedder } = await seeded();
    await remember(db, embedder, { content: "checkout rate limit is 60/min", project: "alpha" });

    // on meaning alone this memory is orthogonal to the question, so it stays out
    const alone = await searchDetailed(db, embedder, "deploy", 8, { project: "alpha" });
    expect(alone.hits.map((h) => h.content)).not.toContain("checkout rate limit is 60/min");

    // but naming a word that is in it brings it back
    const named = await searchDetailed(db, embedder, "deploy checkout", 8, { project: "alpha" });
    const found = named.hits.find((h) => h.content.startsWith("checkout"));
    expect(found?.via).toBe("fts");
    expect(found?.similarity).toBe(0);
  });

  test("a project scope returns that project plus the everywhere notes", async () => {
    const { db, embedder } = await seeded();
    await remember(db, embedder, { content: "deploy conventions", project: "beta" });
    await remember(db, embedder, { content: "deploy habits", project: "alpha", scope: "global" });

    const scoped = await searchDetailed(db, embedder, "deploy", 8, { project: "alpha" });
    expect(scoped.scope).toBe("project");
    const contents = scoped.hits.map((h) => h.content);
    expect(contents).toContain("deploy notes for the release");
    expect(contents).toContain("deploy habits");
    expect(contents).not.toContain("deploy conventions");

    // global + this project's two notes are all that can ever come back
    expect(scoped.searched).toBe(3);
  });

  test("an unscoped read returns the everywhere notes and nothing else", async () => {
    const { db, embedder } = await seeded();
    // No project was declared, so both of alpha's notes are out of scope. The
    // answer is empty — never the rest of the store.
    const result = await searchDetailed(db, embedder, "deploy", 8);
    expect(result.scope).toBe("global");
    expect(result.searched).toBe(0);
    expect(result.hits).toEqual([]);

    await remember(db, embedder, { content: "deploy with the release script", scope: "global" });
    const everywhere = await searchDetailed(db, embedder, "deploy", 8);
    expect(everywhere.searched).toBe(1);
    expect(everywhere.hits.map((h) => h.content)).toEqual(["deploy with the release script"]);
  });

  test("naming a project the office has never heard of is empty, not everything", async () => {
    const { db, embedder } = await seeded();
    const result = await searchDetailed(db, embedder, "deploy", 8, { project: "gamma" });
    expect(result.scope).toBe("project");
    expect(result.searched).toBe(0);
    expect(result.hits).toEqual([]);
  });

  test("an unscoped recent-list is scoped the same way a search is", async () => {
    const { db, embedder } = await seeded();
    await remember(db, embedder, { content: "everywhere habit", scope: "global" });

    const result = await searchDetailed(db, embedder, "", 8);
    expect(result.hits.map((h) => h.content)).toEqual(["everywhere habit"]);
    expect(result.hits.every((h) => h.via === "recent")).toBe(true);
  });

  test("task mode suppresses incidental words and keeps meaning matches", async () => {
    const { db, embedder } = await seeded();
    const opts = { project: "alpha" };
    expect((await searchDetailed(db, embedder, "music notes", 3, opts)).hits).toHaveLength(1);
    expect((await taskContext(db, embedder, "music notes", 3, opts)).hits).toEqual([]);
    expect((await taskContext(db, embedder, "ship", 3, opts)).hits[0].via).toBe("vector");
    await expect(taskContext(db, embedder, "  ", 3, opts)).rejects.toThrow("task description");
  });

  test("task literals survive the word floor and respect scope even for stop words", async () => {
    const { db, embedder } = await seeded();
    const content = "deploy with --no, QUEUE_LIMIT, buildIndex, docs/guide.md and dry-run.";
    await remember(db, embedder, { content, project: "alpha" });
    await remember(db, embedder, { content: "deploy with --no-cache and dry-runner", project: "alpha" });
    await remember(db, embedder, { content: "deploy with --no elsewhere", project: "beta" });
    await remember(db, embedder, { content: "deploy with --no everywhere", scope: "global" });
    const before = db.query("SELECT total_changes() AS n").get();
    for (const term of ["QUEUE_LIMIT", "buildIndex", "docs/guide.md", "dry-run"]) {
      const result = await taskContext(db, embedder, term, 3, { project: "alpha" });
      expect(result.hits).toMatchObject([{ content, via: "identifier" }]);
    }
    const both = await taskContext(db, embedder, "--no", 3, { project: "alpha" });
    expect(both.hits.map(h => h.scope).sort()).toEqual(["global", "project"]);
    expect((await taskContext(db, embedder, "--no")).hits.map(h => h.scope)).toEqual(["global"]);
    expect(db.query("SELECT total_changes() AS n").get()).toEqual(before);
  });

  test("a missing vector never hides word evidence and the lead sees the limitation", async () => {
    const { db, embedder } = await seeded();
    await remember(db, null, { content: "special term", project: "alpha" });
    const opts = { project: "alpha" };
    const partial = await taskContext(db, embedder, "special", 3, opts);
    expect(partial.hits[0].similarity).toBeNull();
    expect(partial.note).toContain("Some memories");
    const offline = await taskContext(db, null, "music notes", 3, opts);
    expect(offline.hits).toHaveLength(1);
    expect(offline.note).toContain("Word matching only");
    const failure = await taskContext(db, { ...embedder, async encode() { throw Error(); } }, "nothing", 3, opts);
    expect(failure.note).toContain("Word matching only");
  });

  test("task mode skips oversized notes, deduplicates and caps the complete bodies", async () => {
    const db = tempDb();
    dbs.push(db);
    const embedder = groupedEmbedder();
    const opts = { project: "alpha" };
    const oversized = await remember(db, embedder, { ...opts, content: "ship " + "a".repeat(1500) });
    const only = await taskContext(db, embedder, "release", 3, opts);
    expect(only.hits).toHaveLength(0);
    expect(only.note).toContain(`#${oversized.id}`);
    expect(only.note).not.toContain("No task match");
    await remember(db, embedder, { ...opts, content: "ship " + "b".repeat(1490) });
    await remember(db, embedder, { ...opts, content: "ship too large for the space left" });
    await remember(db, embedder, { ...opts, content: "ship!" });
    const tight = await taskContext(db, embedder, "release", 3, opts);
    expect(tight.hits.map(h => h.content.length)).toEqual([1495, 5]);
  });

  test("task mode honors smaller limits and counts duplicate bodies once", async () => {
    const db = tempDb();
    dbs.push(db);
    const embedder = groupedEmbedder();
    const opts = { project: "alpha" };
    for (const letter of "aabcd") {
      await remember(db, embedder, { ...opts, content: "ship " + letter.repeat(495) });
    }
    const many = await taskContext(db, embedder, "release", 99, opts);
    expect(new Set(many.hits.map(h => h.content)).size).toBe(3);
    expect(many.hits.map(h => h.content).join("")).toHaveLength(1500);
    expect((await taskContext(db, embedder, "release", 1, opts)).hits).toHaveLength(1);
  });
});
