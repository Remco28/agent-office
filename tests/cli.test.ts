import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { mkdirSync, mkdtempSync, readFileSync, realpathSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { tmpdir } from "node:os";
import { serve, type Office } from "../src/server";
import { groupedEmbedder } from "./helpers";
import { ROOT } from "../src/paths";

describe("CLI and daemon integration", () => {
  let office: Office;
  let dir: string;
  let previous: Record<string, string | undefined>;
  let env: Record<string, string | undefined>;
  const keys = ["OFFICE_HOME", "OFFICE_DB", "OFFICE_SKILLS"];

  async function cli(args: string[], overrides: Record<string, string | undefined> = {}, cwd?: string) {
    const proc = Bun.spawn([process.execPath, join(ROOT, "src/index.ts"), ...args], {
      // Run from a folder that is not a repository, so the results never
      // depend on where the suite itself was started.
      cwd: cwd ?? dir, env: { ...env, ...overrides }, stdout: "pipe", stderr: "pipe",
    });
    const [stdout, stderr, code] = await Promise.all([
      new Response(proc.stdout).text(), new Response(proc.stderr).text(), proc.exited,
    ]);
    if (code !== 0) throw new Error(stderr);
    lastStderr = stderr;
    return args.includes("--text") ? stdout : JSON.parse(stdout);
  }
  let lastStderr = "";

  function gitRepo(name: string): string {
    const path = join(dir, name);
    mkdirSync(path);
    Bun.spawnSync(["git", "init", "-q", path]);
    return realpathSync(path);
  }

  test("outside a repository, a call inherits nothing from the begin before it", async () => {
    const begun = await cli(["begin", "--project", "/p/shared", "--by", "test-3333"]);
    expect(lastStderr).toContain("not a git repository");
    expect(begun.project).toBe("/p/shared");
    expect((await cli(["context", "--by", "test-3333"])).project).toBeNull();
    const repo = gitRepo("repo-x");
    const inRepo = await cli(["begin"], {}, repo);
    expect(inRepo.project).toBe(repo);
    expect(inRepo.project_source).toBe("folder");
  });

  test("a memory with no project is refused, and nothing is saved", async () => {
    // run from a folder that is not a repository, with no --project
    await expect(cli(["remember", "lost fact", "--by", "test-1111"])).rejects.toThrow(/nothing was saved/);
    expect((await cli(["list", "--by", "test-1111"])).memories.map((m: any) => m.content))
      .not.toContain("lost fact");
    expect((await cli(["remember", "everywhere fact", "--global", "--by", "test-1111"])).memory.scope).toBe("global");
    expect((await cli(["remember", "alpha fact", "--project", "/p/alpha", "--by", "test-1111"])).memory.project)
      .toBe("/p/alpha");
  });

  test("the briefing puts the project's own material before the tools list", async () => {
    await cli(["tools", "add", "sometool", "a tool with a long note", "--note", "x".repeat(400)]);
    await cli(["work", "open", "half-done thing", "--project", "/p/alpha", "--by", "test-1111"]);
    await cli(["remember", "alpha fact", "--project", "/p/alpha", "--by", "test-1111"]);
    const keys = Object.keys(await cli(["peek", "--project", "/p/alpha"]));
    for (const early of ["warnings", "open_work", "stale_work", "tidy_note", "notices", "memories"]) {
      for (const late of ["issues", "preferences", "skills", "tools"]) {
        expect(keys.indexOf(early)).toBeLessThan(keys.indexOf(late));
      }
    }
    const text: string = await cli(["peek", "--project", "/p/alpha", "--text"]);
    expect(text.indexOf("half-done thing")).toBeGreaterThan(-1);
    expect(text.indexOf("alpha fact")).toBeGreaterThan(-1);
    expect(text.indexOf("half-done thing")).toBeLessThan(text.indexOf("sometool"));
    expect(text.indexOf("alpha fact")).toBeLessThan(text.indexOf("sometool"));
  });

  test("remember --global says that every project's check-in will carry it", async () => {
    const global = await cli(["remember", "no sudo here", "--global", "--by", "test-1111"]);
    expect(global.note).toContain("every agent that checks in");
    expect(global.note).toContain(`office forget ${global.memory.id}`);
    expect(lastStderr).toContain("saved for every project");
    const local = await cli(["remember", "alpha fact", "--project", "/p/alpha", "--by", "test-1111"]);
    expect(local.note).toBeNull();
  });

  test("forget hands back the memory it deleted, so a correction can quote it", async () => {
    const wrong = await cli(["remember", "the server ends the session", "--project", "/p/alpha", "--by", "test-1111"]);
    const gone = await cli(["forget", String(wrong.memory.id), "--project", "/p/alpha", "--by", "test-2222"]);
    expect(gone.ok).toBe(true);
    expect(gone.forgotten.content).toBe("the server ends the session");
    expect(gone.forgotten.author).toBe("test-1111");
    expect(gone.note).toContain("what was believed before");
    expect(lastStderr).toContain("deleted for good");
    expect((await cli(["list"])).memories.map((m: any) => m.content))
      .not.toContain("the server ends the session");
  });

  test("output longer than a pipe's buffer reaches a reader that is slow to start", async () => {
    await cli(["remember", "y".repeat(90_000), "--project", "/p/alpha", "--by", "test-1111"]);
    // A real pipe with a reader that waits: the CLI has finished writing long
    // before `cat` takes anything. (Bun reads a spawned child's stdout eagerly,
    // so the wait has to happen in the shell.)
    const proc = Bun.spawn(
      ["sh", "-c", '"$0" "$1" list | (sleep 0.4; cat)', process.execPath, join(ROOT, "src/index.ts")],
      { cwd: dir, env, stdout: "pipe", stderr: "pipe" },
    );
    const stdout = await new Response(proc.stdout).text();
    expect(await proc.exited).toBe(0);
    expect(stdout.length).toBeGreaterThan(90_000);
    expect(() => JSON.parse(stdout)).not.toThrow();
  });

  test("a tracked block gets a human decision, never a refresh loop", async () => {
    const repo = gitRepo("legacy");
    await cli(["init"], {}, repo);
    const path = join(repo, "AGENTS.md");
    const legacy = readFileSync(path, "utf8").replace("Only the lead", "Historically the lead");
    writeFileSync(path, legacy);
    expect(Bun.spawnSync(["git", "-C", repo, "add", "AGENTS.md"]).exitCode).toBe(0);
    for (const cmd of ["begin", "peek"]) {
      const reply = await cli([cmd, "--by", "test-1111"], {}, repo);
      expect(reply.section_note).toContain("Git tracks");
      expect(reply.section_note).not.toContain("office init");
      expect(lastStderr).toContain("flag it to the human");
    }
    expect((await cli(["peek", "--project", "/p/elsewhere"], {}, repo)).section_note).toBeNull();
    expect(await cli(["peek", "--text"], {}, repo)).toContain("Git tracks");
    expect(readFileSync(path, "utf8")).toBe(legacy);
  });

  test("begin says when the repository's startup section is behind, and init brings it up to date", async () => {
    const repo = gitRepo("behind");
    await cli(["init"], {}, repo);
    expect((await cli(["begin", "--by", "test-1111"], {}, repo)).section_note).toBeNull();
    const path = join(repo, "AGENTS.md");
    writeFileSync(path, readFileSync(path, "utf8").replace(/^If another agent started you.*\n\n/m, ""));

    const begun = await cli(["begin", "--by", "test-1111"], {}, repo);
    expect(begun.section_note).toContain("run `office init` here");
    expect(lastStderr).toContain("older than the office's current wording");
    // a visit told not to change anything reports it and is not told to run init
    expect((await cli(["peek"], {}, repo)).section_note).toContain("tell the human");
    // checking in to another project from here says nothing about this folder's file
    expect((await cli(["begin", "--project", "/p/elsewhere", "--by", "test-1111"], {}, repo)).section_note).toBeNull();

    const fixed = await cli(["init"], {}, repo);
    expect(fixed.replaced_section).not.toContain("If another agent started you");
    expect(readFileSync(path, "utf8")).toContain("If another agent started you");
    expect((await cli(["begin", "--by", "test-1111"], {}, repo)).section_note).toBeNull();
  });

  test("a moved repository is noticed at check-in, and `office move` brings its notes", async () => {
    const env = { GIT_CONFIG_GLOBAL: "/dev/null", GIT_AUTHOR_NAME: "t", GIT_AUTHOR_EMAIL: "t@t", GIT_COMMITTER_NAME: "t", GIT_COMMITTER_EMAIL: "t@t" };
    const old = gitRepo("before");
    writeFileSync(join(old, "README"), "x\n");
    Bun.spawnSync(["git", "add", "README"], { cwd: old, env: { ...process.env, ...env } });
    Bun.spawnSync(["git", "commit", "-qm", "first"], { cwd: old, env: { ...process.env, ...env } });
    await cli(["begin", "--by", "test-5555"], {}, old);
    await cli(["remember", "old home's note", "--by", "test-5555"], {}, old);
    const moved = join(dir, "after");
    renameSync(old, moved);
    const here = realpathSync(moved);
    await cli(["begin", "--by", "test-5555"], {}, here);
    expect(lastStderr).toContain("shares its git history");
    const result = await cli(["move", old, "--by", "test-5555"], {}, here);
    expect(result).toMatchObject({ ok: true, from: old, to: here, moved: { memories: 1 } });
    const found = await cli(["search", "old home", "--by", "test-5555"], {}, here);
    expect(found.hits.map((h: any) => h.content)).toEqual(["old home's note"]);
  });

  test("the removed office manager role is refused, not silently ignored", async () => {
    await expect(cli(["begin", "--by", "test-4444", "--role", "manager"])).rejects.toThrow(/role was removed/);
    await expect(cli(["begin", "--by", "test-4444"], { OFFICE_ROLE: "manager" })).rejects.toThrow(/role was removed/);
  });

  test("a write from another repository is filed there and says so on stderr", async () => {
    const repo = gitRepo("repo-y");
    const written = await cli(["remember", "y fact", "--by", "test-1111"], {}, repo);
    expect(written.memory.project).toBe(repo);
    expect(written.project_source).toBe("folder");
    expect(lastStderr).toContain("this session began on /p/alpha");
    expect(lastStderr).toContain("start a new agent there");
  });

  beforeEach(async () => {
    dir = mkdtempSync(join(tmpdir(), "office-cli-"));
    previous = Object.fromEntries(keys.map((k) => [k, process.env[k]]));
    process.env.OFFICE_HOME = dir;
    process.env.OFFICE_DB = join(dir, "memory.db");
    process.env.OFFICE_SKILLS = join(dir, "skills");
    mkdirSync(join(dir, "skills", "desktop-polish"), { recursive: true });
    writeFileSync(join(dir, "skills", "desktop-polish", "SKILL.md"),
      "---\nname: desktop-polish\ndescription: Make desktop apps polished.\n---\n");
    office = serve({ embedder: groupedEmbedder([["polished", "beautiful"]]), port: 0 });
    env = { ...process.env, OFFICE_PORT: String(office.port), OFFICE_AUTHOR: undefined,
      OFFICE_PROJECT: undefined, OFFICE_SOURCE: undefined, OFFICE_ROLE: undefined };
    await cli(["begin", "--project", "/p/alpha", "--by", "test-1111"]);
    await cli(["begin", "--project", "/p/beta", "--by", "test-2222"]);
    await cli(["remember", "alpha notes", "--project", "/p/alpha", "--by", "test-1111"]);
    await cli(["remember", "beta notes", "--project", "/p/beta", "--by", "test-2222"]);
    await cli(["work", "open", "alpha task", "--project", "/p/alpha", "--by", "test-1111"]);
    await cli(["work", "open", "beta task", "--project", "/p/beta", "--by", "test-2222"]);
  });

  afterEach(() => {
    office?.stop();
    for (const key of keys) {
      if (previous[key] === undefined) delete process.env[key];
      else process.env[key] = previous[key];
    }
    rmSync(dir, { recursive: true, force: true });
  });

  test("a read's project is its --project or OFFICE_PROJECT, never its session's", async () => {
    for (const args of [["context"], ["context", "--task", "notes"], ["search", "notes"], ["work"]]) {
      // test-1111 began on /p/alpha, but a read that names no project, outside
      // any repository, has none
      const bare = await cli([...args, "--by", "test-1111"]);
      expect(bare.project).toBeNull();
      expect(bare.project_source).toBe("none");
      const mine = await cli([...args, "--by", "test-1111", "--project", "/p/alpha"]);
      expect(mine.project).toBe("/p/alpha");
      expect(mine.project_source).toBe("declared");
      expect(mine.hits?.map((h: any) => h.content) ?? mine.work.map((w: any) => w.title))
        .toEqual([args[0] === "work" ? "alpha task" : "alpha notes"]);
      for (const key of ["OFFICE_PROJECT", "OFFICE_SOURCE"]) {
        const vars = { OFFICE_AUTHOR: "test-1111", [key]: "/p/beta" };
        expect((await cli(args, vars)).project).toBe("/p/beta");
        expect((await cli([...args, "--project", "/p/alpha"], vars)).project).toBe("/p/alpha");
      }
    }
  });

  test("task mode requires a problem, leaves skills to broad search and shows provenance", async () => {
    const project = ["--project", "/p/alpha", "--by", "test-1111"];
    await expect(cli(["context", "--task", "   ", ...project])).rejects.toThrow(/usage: office context/);
    await cli(["remember", "Keep the interface polished with --global.", ...project]);
    const task = await cli(["context", "--task", "beautiful", ...project]);
    expect(task.skill_hits).toBeUndefined();
    expect(task.hits).toMatchObject([{ author: "test-1111", via: "vector", scope: "project" }]);
    const text = await cli(["context", "--text", ...project, "--task", "--", "--global"]);
    expect(text).toContain("by test-1111 [project, identifier]");
    expect((await cli(["context", "beautiful", ...project])).skill_hits).toHaveLength(1);
  });

  test("anonymous and unknown callers cannot borrow named sessions", async () => {
    for (const args of [["context"], ["context", "--task", "notes"], ["search", "notes"], ["work"]]) {
      for (const identity of [[], ["--by", "unknown-3333"]]) {
        const result = await cli([...args, ...identity]);
        expect(result.project).toBeNull();
        expect(result.hits ?? result.work).toEqual([]);
      }
    }
    expect((await cli(["work", "open", "unclaimed"])).unclaimed).toBe(true);
    // The explicit whole-store views retain their intended behavior.
    expect((await cli(["work", "log", "--by", "test-1111"])).work).toHaveLength(3);
    expect((await cli(["list", "--by", "test-1111"])).memories).toHaveLength(2);
  });

  test("context and search discover skills across projects and in text output", async () => {
    for (const cmd of ["context", "search"]) {
      const result = await cli([cmd, "beautiful", "--by", "test-1111"]);
      expect(result.skill_hits).toHaveLength(1);
      expect(result.skill_hits[0]).toMatchObject({ kind: "skill", name: "desktop-polish", via: "vector" });
      expect(result.skill_hits[0].path).toBe(join(dir, "skills/desktop-polish/SKILL.md"));
      expect(result.hits).toEqual([]);
      expect(result.note).toBeNull();
      const text = await cli([cmd, "beautiful", "--text"]);
      expect(text).toContain("desktop-polish");
      expect(text).toContain("SKILL.md");
      expect(text).not.toContain("(none)");
    }
    expect((await cli(["context", "--by", "test-1111"])).skill_hits).toEqual([]);
    const health = await (await fetch(`http://127.0.0.1:${office.port}/health`)).json();
    expect(health.memories).toBe(2); // Skill discovery never persists memory rows.
  });

  test("work note, close, get and memory forget enforce project scope", async () => {
    const repoA = gitRepo("repo-a");
    const repoB = gitRepo("repo-b");
    // Create a commit in repo-a so we can test a linked worktree sharing its scope.
    writeFileSync(join(repoA, "README"), "a\n");
    Bun.spawnSync(["git", "-c", "user.email=t@e", "-c", "user.name=T", "add", "README"], { cwd: repoA });
    Bun.spawnSync(["git", "-c", "user.email=t@e", "-c", "user.name=T", "commit", "-qm", "init"], { cwd: repoA });
    const wtA = join(dir, "repo-a-wt");
    Bun.spawnSync(["git", "worktree", "add", "-q", "-b", "wt", wtA], { cwd: repoA });

    const opened = await cli(["work", "open", "a-only work", "--by", "test-1111"], {}, repoA);
    const workId = String(opened.work.id);

    // Cross-project note and close are refused and leave the item untouched.
    await expect(cli(["work", "note", workId, "wrong repo note", "--by", "test-2222"], {}, repoB))
      .rejects.toThrow(new RegExp(`belongs to ${repoA}, not ${repoB}`));
    await expect(cli(["work", "close", workId, "wrong repo close", "--by", "test-2222"], {}, repoB))
      .rejects.toThrow(new RegExp(`belongs to ${repoA}, not ${repoB}`));
    // /work/get hides other projects' items instead of leaking them.
    const getWrong = await (await fetch(`http://127.0.0.1:${office.port}/work/get`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ id: opened.work.id, cwd_project: repoB }),
    })).json();
    expect(getWrong.work).toBeNull();
    const getRight = await (await fetch(`http://127.0.0.1:${office.port}/work/get`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ id: opened.work.id, cwd_project: repoA }),
    })).json();
    expect(getRight.work.events).toBe(1);
    expect(getRight.work.closed).toBe(false);

    // Blank note validation still runs before ID lookup on direct HTTP calls.
    const blankNote = await fetch(`http://127.0.0.1:${office.port}/work/note`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ id: 999999, text: "   ", cwd_project: repoA }),
    });
    expect(blankNote.status).toBe(400);
    expect((await blankNote.json()).error).toBe("note needs text");

    // Linked worktree shares repo-a's scope and can note and close it.
    const noted = await cli(["work", "note", workId, "from worktree", "--by", "test-1111"], {}, wtA);
    expect(noted.work.events).toBe(2);
    const closed = await cli(["work", "close", workId, "done in worktree", "--by", "test-1111"], {}, wtA);
    expect(closed.work.closed).toBe(true);

    // Unclaimed work is editable unscoped and refused from inside a repo.
    const unclaimed = await cli(["work", "open", "orphan task", "--by", "test-1111"]);
    await expect(cli(["work", "note", String(unclaimed.work.id), "nope", "--by", "test-2222"], {}, repoB))
      .rejects.toThrow(/belongs to unclaimed/);
    await expect(cli(["work", "close", String(unclaimed.work.id), "nope", "--by", "test-2222"], {}, repoB))
      .rejects.toThrow(/belongs to unclaimed/);
    const notedUnclaimed = await cli(["work", "note", String(unclaimed.work.id), "progress", "--by", "test-1111"]);
    expect(notedUnclaimed.work.events).toBe(2);
    const closedUnclaimed = await cli(["work", "close", String(unclaimed.work.id), "cleaned up", "--by", "test-1111"]);
    expect(closedUnclaimed.work.closed).toBe(true);

    // Memory forget enforces project scope, allows global from anywhere, and allows explicit --project with scope_note.
    const memA = await cli(["remember", "repo-a secret rule", "--by", "test-1111"], {}, repoA);
    const memA2 = await cli(["remember", "repo-a second rule", "--by", "test-1111"], {}, repoA);
    const memGlobal = await cli(["remember", "everywhere rule", "--global", "--by", "test-1111"], {}, repoA);
    await expect(cli(["forget", String(memA.memory.id), "--by", "test-2222"], {}, repoB))
      .rejects.toThrow(new RegExp(`belongs to ${repoA}, not ${repoB}`));
    expect((await cli(["list"])).memories.map((m: any) => m.id)).toContain(memA.memory.id);
    // Global memory stays forgettable from another repo.
    expect((await cli(["forget", String(memGlobal.memory.id), "--by", "test-2222"], {}, repoB)).ok).toBe(true);
    // Worktree can forget repo-a's memory.
    expect((await cli(["forget", String(memA.memory.id), "--by", "test-1111"], {}, wtA)).ok).toBe(true);
    // Explicit --project override from repo-b works and emits scope_note warning on stderr.
    const overridden = await cli(["forget", String(memA2.memory.id), "--project", repoA, "--by", "test-2222"], {}, repoB);
    expect(overridden.ok).toBe(true);
    expect(lastStderr).toContain("One agent works in one repository");
    // Missing memory still exits 1 with "no memory #<id>".
    await expect(cli(["forget", "999999", "--by", "test-1111"], {}, repoA)).rejects.toThrow(/no memory #999999/);
  });

  test("briefing warnings stay scoped to service health and exclude global open-work warnings", async () => {
    for (let i = 0; i < 22; i++) {
      await cli(["work", "open", `beta item ${i}`, "--project", "/p/beta", "--by", "test-2222"]);
    }
    const peeked = await cli(["peek", "--project", "/p/alpha", "--by", "test-1111"]);
    expect(peeked.store.work_open).toBeGreaterThanOrEqual(22);
    expect(peeked.warnings).toEqual([]);
  });

  test("unsigned writes warn on stderr (including blank author), while signed writes and forget stay quiet", async () => {
    const repo = gitRepo("signing");
    const mem = await cli(["remember", "unsigned fact"], {}, repo);
    expect(lastStderr).toContain("unsigned write");
    await cli(["remember", "whitespace author fact", "--by", "   "], {}, repo);
    expect(lastStderr).toContain("unsigned write");
    await cli(["remember", "signed fact", "--by", "test-1111"], {}, repo);
    expect(lastStderr).not.toContain("unsigned write");
    const w = await cli(["work", "open", "unsigned task"], {}, repo);
    expect(lastStderr).toContain("unsigned write");
    await cli(["work", "note", String(w.work.id), "unsigned note"], {}, repo);
    expect(lastStderr).toContain("unsigned write");
    await cli(["work", "close", String(w.work.id), "unsigned close"], {}, repo);
    expect(lastStderr).toContain("unsigned write");
    const iss = await cli(["issue", "open", "unsigned issue"], {}, repo);
    expect(lastStderr).toContain("unsigned write");
    await cli(["issue", "close", String(iss.issue.id), "resolved"], {}, repo);
    expect(lastStderr).toContain("unsigned write");
    // Forget deletes a row without storing an author, so no unsigned-write warning.
    await cli(["forget", String(mem.memory.id)], {}, repo);
    expect(lastStderr).not.toContain("unsigned write");
  });

  test("office work show returns bounded chronological trails within project scope", async () => {
    const repoA = gitRepo("show-a");
    const repoB = gitRepo("show-b");
    const opened = await cli(["work", "open", "multi-step work", "--by", "test-1111"], {}, repoA);
    const id = String(opened.work.id);
    for (const step of ["step 1", "step 2", "step 3", "step 4"]) {
      await cli(["work", "note", id, step, "--by", "test-1111"], {}, repoA);
    }

    const full = await cli(["work", "show", id, "--by", "test-1111"], {}, repoA);
    expect(full.work.id).toBe(opened.work.id);
    expect(full.events_total).toBe(5);
    expect(full.events_omitted).toBe(0);
    expect(full.events.map((e: any) => e.text)).toEqual([
      "multi-step work",
      "step 1",
      "step 2",
      "step 3",
      "step 4",
    ]);

    // Bounded --limit keeps open event + recent tail and reports omitted count.
    const limited = await cli(["work", "show", id, "--limit", "3", "--by", "test-1111"], {}, repoA);
    expect(limited.events_omitted).toBe(2);
    expect(limited.events.map((e: any) => e.text)).toEqual(["multi-step work", "step 3", "step 4"]);

    // --limit 1 returns only the opening event cleanly.
    const one = await cli(["work", "show", id, "--limit", "1", "--by", "test-1111"], {}, repoA);
    expect(one.events_omitted).toBe(4);
    expect(one.events.map((e: any) => e.text)).toEqual(["multi-step work"]);
    const oneText: string = await cli(["work", "show", id, "--limit", "1", "--text", "--by", "test-1111"], {}, repoA);
    expect(oneText).toContain("4 event(s) omitted");

    // Invalid --limit falls back to default instead of becoming 1 via Number(null).
    const badLim = await cli(["work", "show", id, "--limit", "abc", "--by", "test-1111"], {}, repoA);
    expect(badLim.events_omitted).toBe(0);
    expect(badLim.events).toHaveLength(5);

    // Cross-project and missing IDs both exit 1 with "no work #<id> in this project".
    await expect(cli(["work", "show", id, "--by", "test-2222"], {}, repoB))
      .rejects.toThrow(new RegExp(`no work #${id} in this project`));
    await expect(cli(["work", "show", "999999", "--by", "test-1111"], {}, repoA))
      .rejects.toThrow(/no work #999999 in this project/);
  });
});
