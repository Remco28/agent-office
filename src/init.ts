import {
  closeSync,
  constants,
  existsSync,
  fstatSync,
  ftruncateSync,
  lstatSync,
  mkdirSync,
  openSync,
  readdirSync,
  readFileSync,
  readlinkSync,
  statSync,
  symlinkSync,
  writeFileSync,
  writeSync,
} from "node:fs";
import { basename, dirname, join, relative, resolve, sep } from "node:path";
import { ROOT, skillsDir } from "./paths";
import { displayName, gitEnv, homeDir, isHome, realPath, resolveGitProject } from "./scope";

export type InitResult = {
  ok: true;
  project: string;
  name: string;
  worktree: string;
  already_initialized: boolean;
  git_initialized: boolean;
  actions: string[];
  /** What init found and deliberately left alone, and why. Printed on stderr. */
  warnings: string[];
  /**
   * The old Agent Office section, when init replaced it with the current
   * wording. This may be the only copy left.
   */
  replaced_section: string | null;
  message: string;
};

const OFFICE_MARKER = "<!-- agent-office -->";
/** Where init's section stops, so init can replace its own text and nothing else. */
const OFFICE_END = "<!-- /agent-office -->";
/**
 * Sections written before the end marker existed all stop at this line. It is
 * only used to find the end of such a section; the current wording may end
 * differently.
 */
const LEGACY_LAST_LINE = "`office help` lists every command.";

/** Machine-local instructions for the checkout the lead works in. */
export function buildOfficeSection(projectName: string): string {
  return `${OFFICE_MARKER}
## Agent Office

This repository (\`${projectName}\`) uses **Agent Office**, the shared working memory for agents on this machine. You arrive with no memory of earlier sessions: the office is how you pick up what the last agent knew, and how the next one picks up from you. Code goes in git; everything else worth keeping goes in the office.

**One agent, one repository.** Work only in this repository. If you are asked to work in another one, suggest that the human start a new agent there instead of switching.

### Start

If another agent started you as a worker, reviewer or delegate, or you are running a background job, do not use Agent Office at all. Skip setup, check-in, reads and writes, even on a large assignment or in a shared checkout. Report back to the lead. This takes precedence over any Office steps in skills.

Only the lead working directly with the human uses Office. Give delegates the context they need and tell them to stay out of Office. Verify their results and record the handoff yourself. This rule follows the role in the conversation, even in another worktree.

**Keep setup local.** Never stage or commit this generated section, the CLAUDE.md link or the .agents/skills and .claude/skills links. Stage project files explicitly. If a file mixes Office setup and project rules, flag it to the human before changing what git tracks. Never ignore or untrack their rules. In a fresh checkout, the lead can restore local setup with \`office init\`.

1. Check in from inside this repository (any git worktree of it counts):
   \`\`\`bash
   office begin --by <your-tool>        # for example --by codex
   \`\`\`
   If you have been told not to change anything, run \`office peek --by <your-tool>\` instead.
2. A writable check-in gives back a numbered name for this run, like \`codex-4821\`. Use it on every later call (\`--by codex-4821\`, or in a persistent shell \`export OFFICE_AUTHOR=codex-4821\`), so what you write is signed.
3. Read the briefing: the tools and skills this machine has, unfinished work, recent activity, and this project's memories. Prefer a listed tool or skill to building your own.
4. Start your first reply to the human with:
   > \`Working on ${projectName} within Agent Office (<numbered-name>).\`

### While you work

**Write while you still know it.** You will not know when your session ends.

- **Work log, the handoff:** \`office work open "<title>"\`, then \`office work note <id> "<where you got to>"\` as you go, and \`office work close <id> "<outcome>"\` once the work is finished, not when one step of it is. A note says where you stopped and what you would check next, not every file you touched. Write one note per stopping point (a piece finished, a decision, a dead end), not one per step: a log of hundreds of notes on one item is never read again.
- **Memories:** Save durable decisions, corrections, explicit preferences and rejected approaches while they are fresh. Include useful conventions and hard-won discoveries. Check existing memories with \`office search\` first. Skip duplicates. Use \`office remember "<fact>"\` to say when it applies, what to do and why. Keep useful names and error messages. For corrections, explain what changed and why. \`office forget <id>\` removes a wrong memory. Leave guesses and unsettled ideas out. Use \`--global\` only for rules that hold in every project. Never store secrets, \`.env\` contents, source dumps or progress chatter.
- **Before closing work, handing off or changing subjects:** Ask what the next agent would otherwise rediscover or make the human repeat. Save only what is missing and worth keeping. Often that is nothing. In read-only work, leave the record alone.
- **Finding things:** Before a substantive task, think about which past decisions or constraints could matter. Run \`office context --task "<short description of the problem>"\` with useful terms and no secrets. Repeat when the task changes materially. Skip routine continuations. Use \`office search "<words>"\` for a specific fact or a wider search if the compact lookup misses something.
- **Tools:** \`office tools add <name> --use "<command>" "<what it is>"\` for anything installed here that you would want again.
- **Files outside this repository:** before you change one (a tool's settings, a shared config), copy the original next to it, for example \`settings.toml.bak\`, and say in your work note what you changed and where. Git cannot undo it, and the next agent will not know.
- **Deleting:** never delete or overwrite something you did not create without asking the human first.
- **Committing:** commit, or ask the human to, before a large change, so it can be undone.
- **Temporary files:** put them in your scratch folder (or the system temp folder), never in this repository or the home folder. Link big dependency folders (\`node_modules\`, \`.venv\`) rather than copying them. Delete what you made before you finish, and say in your work note if you left anything.
- **Issues:** when the office itself is in your way (not a bug in this repository), check \`office issues\`, then \`office issue open "<what>"\`, or add a note to the one already there.

\`office help\` lists every command.
${OFFICE_END}
`;
}

/** How a file's Agent Office section compares with the current wording. */
export type SectionState =
  /** No section of init's: none at all, or one a person wrote under their own heading. */
  | "none"
  | "current"
  /** Init's section, in older wording (or edited). Init can replace it. */
  | "stale"
  /** Init's marker with no end to be found, so init cannot tell what is its own. */
  | "unbounded";

/** Where init's own section sits in a file: from its marker to its end. */
function sectionSpan(content: string): { start: number; end: number } | null {
  const start = content.indexOf(OFFICE_MARKER);
  if (start < 0) return null;
  const endMarker = content.indexOf(OFFICE_END, start);
  if (endMarker >= 0) return { start, end: endMarker + OFFICE_END.length };
  const last = content.indexOf(LEGACY_LAST_LINE, start);
  return last < 0 ? null : { start, end: last + LEGACY_LAST_LINE.length };
}

export function sectionState(content: string, projectName: string): SectionState {
  if (!content.includes(OFFICE_MARKER)) return "none";
  const span = sectionSpan(content);
  if (!span) return "unbounded";
  const current = buildOfficeSection(projectName).trimEnd();
  const found = content.slice(span.start, span.end);
  // A section written before the end marker existed, with today's wording, is
  // current: adding the marker alone is not worth a change in every project.
  return found === current || `${found}\n${OFFICE_END}` === current ? "current" : "stale";
}

/** Check the caller's checkout. Only untracked sections can be refreshed. */
export function startupSectionStatus(cwd = process.cwd()): "tracked" | "stale" | null {
  try {
    const git = resolveGitProject(realPath(cwd));
    if (!git) return null;
    const path = join(git.worktreeRoot, "AGENTS.md");
    if (inspect(path).kind !== "file") return null;
    const content = readFileSync(path, "utf8");
    if (!content.includes(OFFICE_MARKER)) return null;
    const claude = join(git.worktreeRoot, "CLAUDE.md");
    if (trackedInstructions(trackedSetupPaths(git.worktreeRoot), path, claude)) return "tracked";
    if (sharedElsewhere(path, claude)) return null;
    return sectionState(content, displayName(git.repoRoot)) === "stale" ? "stale" : null;
  } catch {
    return null;
  }
}

/**
 * Whether a file already carries the office section: init's own marker, or a
 * heading of that name a person wrote. A passing mention of the words does not
 * count, or a project could be reported set up with no startup steps in it.
 */
function hasOfficeInstructions(content: string): boolean {
  return content.includes(OFFICE_MARKER) || /^#{1,6}\s+agent[ -]office\s*$/im.test(content);
}

/** A line Claude Code reads as "include AGENTS.md here". */
function importsAgents(content: string): boolean {
  return content.split(/\r?\n/).some((line) => /^@(\.\/)?AGENTS\.md\s*$/.test(line.trim()));
}

type Entry =
  | { kind: "missing" }
  | { kind: "file" }
  | { kind: "dir" }
  | { kind: "link"; target: string; broken: boolean }
  | { kind: "other" };

/** What is at `path`, without following it if it is a link. */
function inspect(path: string): Entry {
  let stat;
  try {
    stat = lstatSync(path);
  } catch {
    return { kind: "missing" };
  }
  if (stat.isSymbolicLink()) {
    const target = resolve(dirname(path), readlinkSync(path));
    return { kind: "link", target, broken: !existsSync(path) };
  }
  if (stat.isFile()) return { kind: "file" };
  if (stat.isDirectory()) return { kind: "dir" };
  return { kind: "other" };
}

function isInside(path: string, root: string): boolean {
  const rel = relative(root, path);
  return rel === "" || (rel !== ".." && !rel.startsWith(`..${sep}`) && !rel.startsWith(sep));
}

/** The deepest folder at or above `path` that exists, and the names below it. */
function nearestExisting(path: string): { existing: string; rest: string[] } {
  const rest: string[] = [];
  let current = path;
  while (!existsSync(current)) {
    const parent = dirname(current);
    if (parent === current) break;
    rest.unshift(basename(current));
    current = parent;
  }
  return { existing: current, rest };
}

/**
 * Git repositories somewhere below `dir`, a few levels down. A folder that
 * holds other projects (`~/Projects`) is not a project: its CLAUDE.md would be
 * read by every Claude agent in every repository under it. Dependency and
 * hidden folders are not looked in, and a link is never followed further than
 * asking whether it points at a repository. It looks a few folders down only:
 * projects are not kept buried deep.
 */
function nestedRepos(dir: string, depth = 3): string[] {
  const found: string[] = [];
  const walk = (current: string, left: number) => {
    let names: string[];
    try {
      names = readdirSync(current);
    } catch {
      return;
    }
    for (const name of names) {
      if (name.startsWith(".") || name === "node_modules") continue;
      const child = join(current, name);
      const kind = inspect(child).kind;
      if (kind === "link") {
        if (existsSync(join(child, ".git"))) found.push(child);
        continue;
      }
      if (kind !== "dir") continue;
      if (existsSync(join(child, ".git"))) found.push(child);
      else if (left > 1) walk(child, left - 1);
      if (found.length >= 3) return;
    }
  };
  walk(dir, depth);
  return found;
}

/** What git says about `dir`, for the cases where it says "not a repository". */
function gitComplaint(dir: string): string {
  try {
    const proc = Bun.spawnSync(["git", "-C", dir, "rev-parse", "--git-dir"], {
      stdout: "pipe",
      stderr: "pipe",
      env: gitEnv(),
    });
    return proc.exitCode === 0 ? "" : proc.stderr.toString("utf8").trim();
  } catch {
    return "git is not installed";
  }
}

/** Whether `dir` is inside a git repository's own data folder, or is a bare repository. */
function inGitData(dir: string): boolean {
  let proc;
  try {
    proc = Bun.spawnSync(
      ["git", "-C", dir, "rev-parse", "--is-inside-git-dir", "--is-bare-repository"],
      { stdout: "pipe", stderr: "pipe", env: gitEnv() },
    );
  } catch {
    return false;
  }
  if (proc.exitCode !== 0) return false;
  return proc.stdout.toString("utf8").split(/\s+/).includes("true");
}

/**
 * Whether a file has another name besides `alsoAllowed`: a hard link is the
 * same file under two names, and writing to one writes to both.
 */
function sharedElsewhere(path: string, alsoAllowed: string): boolean {
  const stat = statSync(path);
  if (stat.nlink <= 1) return false;
  return stat.nlink > 2 || !sameFile(path, alsoAllowed);
}

/** Whether two names are the same file (a hard link). */
function sameFile(a: string, b: string): boolean {
  try {
    const x = lstatSync(a);
    const y = lstatSync(b);
    return x.ino === y.ino && x.dev === y.dev;
  } catch {
    return false;
  }
}

/** Make a link unless the same link is already there; false when nothing was made. */
function linkOnce(target: string, path: string): boolean {
  try {
    symlinkSync(target, path);
    return true;
  } catch (err) {
    if ((err as NodeJS.ErrnoException).code !== "EEXIST") throw err;
    const entry = inspect(path);
    if (entry.kind === "link" && realPath(entry.target) === realPath(resolve(dirname(path), target))) {
      return false;
    }
    throw err;
  }
}

/**
 * Append the section through one descriptor that refuses to follow a link, so
 * a link put in place since planning is not written through, and the bytes
 * already there stay exactly as they are. "present" when another init got
 * there first.
 */
function appendSection(path: string, claudePath: string, section: string): "appended" | "present" | "changed" {
  let fd: number;
  try {
    fd = openSync(path, constants.O_RDWR | constants.O_APPEND | constants.O_NOFOLLOW);
  } catch (err) {
    if ((err as NodeJS.ErrnoException).code === "ELOOP") return "changed";
    throw err;
  }
  try {
    const stat = fstatSync(fd);
    if (stat.nlink > 1 && sharedElsewhere(path, claudePath)) return "changed";
    const existing = readFileSync(fd);
    if (hasOfficeInstructions(existing.toString("utf8"))) return "present";
    const tail = existing.subarray(-2).toString("latin1");
    const gap = tail.endsWith("\n\n") ? "" : tail.endsWith("\n") ? "\n" : "\n\n";
    writeSync(fd, `${gap}${section}`);
    return "appended";
  } finally {
    closeSync(fd);
  }
}

/**
 * Replace init's own section with the current wording, in place, through one
 * descriptor that refuses to follow a link. Everything outside the section
 * keeps its bytes. Returns the text that was replaced, "current" when another
 * init got there first, or "changed" when the file is no longer one init may
 * write to.
 */
function replaceSection(
  path: string,
  claudePath: string,
  projectName: string,
): { replaced: string } | "current" | "changed" {
  let fd: number;
  try {
    fd = openSync(path, constants.O_RDWR | constants.O_NOFOLLOW);
  } catch (err) {
    if ((err as NodeJS.ErrnoException).code === "ELOOP") return "changed";
    throw err;
  }
  try {
    const stat = fstatSync(fd);
    if (stat.nlink > 1 && sharedElsewhere(path, claudePath)) return "changed";
    const existing = readFileSync(fd).toString("utf8");
    const state = sectionState(existing, projectName);
    if (state === "current") return "current";
    const span = sectionSpan(existing);
    if (state !== "stale" || !span) return "changed";
    const next = Buffer.from(
      existing.slice(0, span.start) + buildOfficeSection(projectName).trimEnd() + existing.slice(span.end),
      "utf8",
    );
    writeSync(fd, next, 0, next.length, 0);
    ftruncateSync(fd, next.length);
    return { replaced: existing.slice(span.start, span.end) };
  } finally {
    closeSync(fd);
  }
}

/** Include indexed paths even if the user removed the working copy. */
function trackedSetupPaths(dir: string): Set<string> {
  const result = Bun.spawnSync(
    ["git", "-C", dir, "ls-files", "-z", "--", "AGENTS.md", "CLAUDE.md", ".agents", ".claude"],
    { env: gitEnv(), stdout: "pipe", stderr: "pipe", timeout: 10_000 },
  );
  if (result.exitCode !== 0) throw new Error("could not check tracked setup files, init changed nothing");
  return new Set(result.stdout.toString().split("\0").filter(Boolean));
}

function trackedInstructions(tracked: Set<string>, agents: string, claude: string): boolean {
  return tracked.has("AGENTS.md") ||
    (tracked.has("CLAUDE.md") && sameFile(agents, claude));
}

const LOCAL_SETUP =
  "Keep Office setup local. Never stage or commit the generated AGENTS.md section, CLAUDE.md link, " +
  ".agents/skills or .claude/skills links. Stage project files explicitly. Ignore only confirmed " +
  "Office-only paths. Flag mixed files to the human before changing what git tracks.";

/**
 * Set up a repository to work with Agent Office (`office init`).
 *
 * It looks at everything first and writes only once it has decided, so a
 * refusal leaves the folder exactly as it was. It never edits, replaces or
 * removes a link it finds, never writes outside the folder it was given, and
 * never hides anything from git. What it leaves alone is said in `warnings`.
 * It records nothing in git's config: the project is always the folder git
 * reports, so a copied repository is a project of its own.
 *
 * Idempotent:
 * 1. Initializes a local Git repository if none exists yet (`git init`).
 * 2. Links `.claude/skills` and `.agents/skills` to the office skills folder.
 * 3. Creates or updates `AGENTS.md` with the session startup procedure, and
 *    links `CLAUDE.md -> AGENTS.md` if `CLAUDE.md` is not already present.
 *    A section init wrote earlier, in older wording, is replaced between its
 *    markers and handed back in `replaced_section`; nothing else in the file
 *    changes.
 * 4. Reports `already_initialized: true` when everything is already set up.
 */
export function initProject(
  targetDir = process.cwd(),
  opts: { skillsPath?: string } = {},
): InitResult {
  let raw = targetDir.trim();
  if (raw === "~") raw = homeDir();
  else if (raw.startsWith("~/")) raw = join(homeDir(), raw.slice(2));
  const dir = resolve(raw).replace(/\/+$/, "") || "/";
  const home = realPath(homeDir());
  const officeRoot = realPath(ROOT);

  // Compare real folders: a target reached through a link is the folder the
  // link points at, and one that does not exist yet is judged by its parent.
  const { existing, rest } = nearestExisting(dir);
  const target = rest.length ? join(realPath(existing), ...rest) : realPath(existing);

  if (target === home) {
    throw new Error("refusing to initialize $HOME — run `office init` inside a project folder");
  }

  const enclosing = resolveGitProject(existing);
  if (enclosing?.repoRoot === officeRoot && target !== enclosing.worktreeRoot) {
    throw new Error(`${dir} is inside the agent-office checkout. Run init at the repository root.`);
  }

  if (inGitData(existing)) {
    throw new Error(
      `${dir} is inside a git repository's own data folder (or a bare repository); ` +
        "run `office init` in a working folder of that repository",
    );
  }

  if (enclosing && isHome(enclosing.repoRoot) && enclosing.worktreeRoot !== home) {
    throw new Error(
      `${dir} is a worktree of the git repository at your home folder (${home}); Agent Office ` +
        "never sets up the home folder's repository, so agents there would get no project"
    );
  }

  if (enclosing && enclosing.worktreeRoot !== target) {
    if (enclosing.worktreeRoot === home) {
      throw new Error(
        `${dir} is inside a git repository at your home folder (${home}); Agent Office never ` +
          `sets up the home folder. To make ${dir} its own project, run \`git init ${dir}\` first`,
      );
    }
    throw new Error(
      `${dir} is inside the git repository ${enclosing.worktreeRoot}. To set up that ` +
        `repository, run \`office init ${enclosing.worktreeRoot}\`. To make ${dir} its own ` +
        `project, run \`git init ${dir}\` first`,
    );
  }

  if (!enclosing) {
    // A `.git` git cannot read: `git init` would write through a link, or into
    // a repository git refuses to trust. A plain folder it simply repairs.
    const dotGit = inspect(join(target, ".git"));
    const complaint = dotGit.kind === "missing" ? "" : gitComplaint(target);
    if (/dubious ownership/i.test(complaint)) {
      throw new Error(
        `${dir} is a git repository owned by another user, which git will not use until it is ` +
          "marked safe (`git config --global --add safe.directory <path>`); init changed nothing",
      );
    }
    if (dotGit.kind === "link" || dotGit.kind === "file") {
      throw new Error(
        `${dir}/.git is a ${dotGit.kind === "link" ? "link" : "file"} that git cannot read as a ` +
          "repository; init would write through it, so it changed nothing. Fix or remove it first",
      );
    }
    const held = nestedRepos(target);
    if (held.length) {
      throw new Error(
        `${dir} holds other git repositories (${held.join(", ")}); a folder of projects is not ` +
          "a project, and its CLAUDE.md would reach every agent under it. Run `office init` " +
          "in each project instead",
      );
    }
  }

  // Everything below is decided before anything is written.
  const worktreeRoot = enclosing?.worktreeRoot ?? target;
  const actions: string[] = [];
  const warnings: string[] = [];
  const targetSkills = resolve(opts.skillsPath ?? skillsDir());
  const tracked = enclosing ? trackedSetupPaths(worktreeRoot) : new Set<string>();
  const ownsPath = (name: string) =>
    tracked.has(name) || [...tracked].some((path) => path.startsWith(name + "/"));

  const skillLinks: { harnessDir: string; kind: Entry["kind"]; real: string }[] = [];
  // `.claude` may be a link to `.agents` (or the reverse): one real folder gets one link.
  const plannedReal = new Set<string>();
  for (const harnessDir of [".claude", ".agents"]) {
    const parent = join(worktreeRoot, harnessDir);
    const entry = inspect(parent);
    if (entry.kind === "link") {
      const real = realPath(entry.target);
      const inside = isInside(real, realPath(worktreeRoot));
      if (entry.broken || !inside || !statSync(parent).isDirectory()) {
        warnings.push(
          `${harnessDir} is a link to ${entry.target}` +
            (entry.broken ? " (broken)" : "") +
            (inside ? "" : ", outside this repository") +
            `; nothing was created in it. Link ${harnessDir}/skills there yourself if that is ` +
            "what you want",
        );
        continue;
      }
    } else if (entry.kind !== "missing" && entry.kind !== "dir") {
      warnings.push(`${harnessDir} exists and is not a folder; ${harnessDir}/skills was not linked`);
      continue;
    }
    const linkPath = join(parent, "skills");
    const realLink = join(realPath(parent), "skills");
    if (plannedReal.has(realLink)) continue;
    plannedReal.add(realLink);
    const existingLink = inspect(linkPath);
    const name = relative(worktreeRoot, realLink);
    if (tracked.has(harnessDir) || ownsPath(name)) {
      warnings.push(`Git tracks ${harnessDir} or its skills. Left it alone. Check for local links before staging.`);
      continue;
    }
    if (existingLink.kind === "missing") {
      skillLinks.push({ harnessDir, kind: entry.kind, real: realPath(parent) });
    }
    else if (existingLink.kind !== "link" || realPath(existingLink.target) !== realPath(targetSkills)) {
      warnings.push(
        `${harnessDir}/skills already exists and is not a link to the office's skills; it was ` +
          "left alone, so the office skills are not loaded from it",
      );
    }
  }

  const agentsPath = join(worktreeRoot, "AGENTS.md");
  const claudePath = join(worktreeRoot, "CLAUDE.md");
  const agents = inspect(agentsPath);
  const claude = inspect(claudePath);
  let agentsWrite: "create" | "append" | "refresh" | null = null;
  let sectionPresent = false;
  const trackedAgents = trackedInstructions(tracked, agentsPath, claudePath) || ownsPath("AGENTS.md");
  if (trackedAgents) {
    // A project may supply its own startup instructions, including this repo's developer guide.
    const content = agents.kind === "file" ? readFileSync(agentsPath, "utf8") : "";
    sectionPresent = hasOfficeInstructions(content) && !content.includes(OFFICE_MARKER);
    if (!sectionPresent) {
      warnings.push(
        "Git tracks AGENTS.md or another name for it. Left it unchanged. Flag any existing Office " +
        "block to the human. The lead can run `office begin --by <tool>` directly.",
      );
    }
  } else if (agents.kind === "missing") {
    agentsWrite = "create";
  } else if (agents.kind === "file") {
    const content = readFileSync(agentsPath, "utf8");
    if (hasOfficeInstructions(content)) {
      sectionPresent = true;
      // The one thing init changes in a file it finds: its own section, when
      // the wording has moved on. A section a person wrote has no marker and
      // is never touched.
      const state = sectionState(content, displayName(enclosing?.repoRoot ?? target));
      if (state === "unbounded") {
        warnings.push(
          "AGENTS.md has the Agent Office marker, but the end of the section could not be found " +
            "(its last line was changed), so init did not replace it. Delete that section and " +
            "rerun `office init` to get the current wording",
        );
      } else if (state === "stale") {
        if (sharedElsewhere(agentsPath, join(worktreeRoot, "CLAUDE.md"))) {
          warnings.push(
            "AGENTS.md has an older Agent Office section, but it is a hard link: the same file " +
              "also has another name, possibly outside this repository, so init did not change it",
          );
        } else agentsWrite = "refresh";
      }
    } else if (sharedElsewhere(agentsPath, join(worktreeRoot, "CLAUDE.md"))) {
      warnings.push(
        "AGENTS.md is a hard link: the same file also has another name, possibly outside this " +
          "repository, so init did not change it. The lead can run `office begin --by <tool>` directly",
      );
    } else {
      agentsWrite = "append";
      warnings.push("AGENTS.md will mix project content and local setup. Keep the project text visible to git.");
    }
  } else if (agents.kind === "link") {
    const toOffice = realPath(agents.target) === realPath(join(officeRoot, "AGENTS.md"));
    if (toOffice) sectionPresent = true;
    warnings.push(
      toOffice
        ? "AGENTS.md is a link to the office's own AGENTS.md (the old setup), so agents here " +
            "read the office's full guidance; left as it is. To use a project file instead, " +
            "remove the link and rerun `office init`"
        : `AGENTS.md is a link to ${agents.target}${agents.broken ? " (broken)" : ""}; init did ` +
            "not change it. The lead can run `office begin --by <tool>` directly",
    );
  } else {
    warnings.push("AGENTS.md exists and is not a file; it was left alone");
  }

  // A link to a folder is no use to Claude Code, so only a file (or a link) gets one.
  const linkClaude = claude.kind === "missing" && !ownsPath("CLAUDE.md") &&
    (agentsWrite !== null || sectionPresent);
  if (ownsPath("CLAUDE.md") && (claude.kind === "missing" || claude.kind === "link" ||
      (claude.kind === "file" && readFileSync(claudePath, "utf8").includes(OFFICE_MARKER)))) {
    warnings.push("Git tracks CLAUDE.md. Left it alone. Flag any Office setup there to the human.");
  }
  if (claude.kind === "link") {
    if (realPath(claude.target) !== realPath(agentsPath) && claude.target !== agentsPath) {
      warnings.push(
        `CLAUDE.md is a link to ${claude.target}${claude.broken ? " (broken)" : ""}, not to ` +
          "AGENTS.md. Claude Code reads CLAUDE.md, so Claude agents here may not see the " +
          "Agent Office steps; init left it alone",
      );
    }
  } else if (claude.kind === "file" && !sameFile(claudePath, agentsPath)) {
    const content = readFileSync(claudePath, "utf8");
    if (!hasOfficeInstructions(content) && !importsAgents(content)) {
      warnings.push(
        "CLAUDE.md exists and has no Agent Office startup steps. It was left alone, " +
          "so the lead may need to run `office begin --by <tool>` directly",
      );
    }
  }

  // Writes.
  // Written at the real folder that was checked, not through the path as typed.
  try {
    mkdirSync(target, { recursive: true });
  } catch (err) {
    throw new Error(
      `could not create ${dir} (${(err as NodeJS.ErrnoException).code}): it, or a folder on the ` +
        "way to it, is a file or a broken link; init changed nothing",
    );
  }
  let gitInitialized = false;
  let git = enclosing;
  if (!git) {
    const initProc = Bun.spawnSync(["git", "init", target], {
      stdout: "pipe",
      stderr: "pipe",
      // English, so "Reinitialized" can be read below whatever the user's language.
      env: { ...gitEnv(), LC_ALL: "C" },
    });
    // Another init may have made the repository a moment ago: git then fails, or
    // succeeds saying it reinitialized one. Neither is this init's doing.
    const reinitialized = /^Reinitialized existing/.test(initProc.stdout.toString("utf8"));
    git = initProc.exitCode === 0 && !reinitialized ? null : resolveGitProject(target);
    // The other init may still be writing its repository: look again briefly.
    for (let tries = 0; initProc.exitCode !== 0 && !git && tries < 10; tries += 1) {
      Bun.sleepSync(50);
      git = resolveGitProject(target);
    }
    // A `.git` git could not read before, which `git init` has now repaired.
    if (reinitialized && git) actions.push("repaired git repository");
    if (initProc.exitCode !== 0 && !git) {
      const err = initProc.stderr.toString("utf8").trim() || "git init failed";
      throw new Error(`could not initialize git repository in ${dir}: ${err}`);
    }
    if (!git) {
      gitInitialized = true;
      actions.push("initialized git repository");
      git = resolveGitProject(target);
    }
    if (!git) {
      throw new Error(`git repository initialized at ${dir}, but could not resolve git paths`);
    }
  }

  const { repoRoot } = git;
  const projectName = displayName(repoRoot);

  // 1. Link `.claude/skills` and `.agents/skills` to the office skills directory.
  // Each place is looked at again first: another init, or the user, may have
  // got there since the plan was made.
  // The link is made inside the real folder that was checked, so a `.claude`
  // that started as a link is not followed again. A plain `.claude` swapped for
  // a link in the instant between check and link cannot be stopped from here
  // (there is no link-at-a-folder-handle call); it is looked at again afterwards
  // and named.
  for (const { harnessDir, kind, real } of skillLinks) {
    const parent = join(worktreeRoot, harnessDir);
    const changed = () => warnings.push(`${harnessDir} changed while init ran; ${harnessDir}/skills was not linked`);
    if (kind === "missing") {
      try {
        mkdirSync(real);
      } catch (err) {
        const code = (err as NodeJS.ErrnoException).code;
        if (code !== "EEXIST") throw err;
        // Another init may have made the same plain folder; a link is a change.
        if (inspect(parent).kind !== "dir") {
          changed();
          continue;
        }
      }
    } else if (inspect(parent).kind !== kind || realPath(parent) !== real) {
      changed();
      continue;
    }
    if (linkOnce(targetSkills, join(real, "skills"))) actions.push(`linked ${harnessDir}/skills`);
    if (realPath(parent) !== real) {
      warnings.push(
        `${harnessDir} changed while init ran; check where ${harnessDir}/skills was linked ` +
          `(${join(real, "skills")})`,
      );
    }
  }

  // 2. Ensure `AGENTS.md` has the Agent Office startup procedure.
  let replacedSection: string | null = null;
  if (agentsWrite === "create") {
    try {
      writeFileSync(agentsPath, `# ${projectName}\n\n${buildOfficeSection(projectName)}`, {
        encoding: "utf8",
        flag: "wx",
      });
      actions.push("created AGENTS.md");
      sectionPresent = true;
    } catch (err) {
      if ((err as NodeJS.ErrnoException).code !== "EEXIST") throw err;
      if (inspect(agentsPath).kind === "file" && hasOfficeInstructions(readFileSync(agentsPath, "utf8"))) {
        sectionPresent = true;
      } else {
        warnings.push("AGENTS.md appeared while init ran and was left alone; rerun `office init`");
      }
    }
  } else if (agentsWrite === "append") {
    const result = appendSection(agentsPath, claudePath, buildOfficeSection(projectName));
    if (result === "appended") actions.push("updated AGENTS.md with Agent Office startup");
    if (result === "changed") {
      warnings.push(
        "AGENTS.md became a link, or gained another name, while init ran and was left alone; " +
          "rerun `office init`",
      );
    } else sectionPresent = true;
  } else if (agentsWrite === "refresh") {
    const result = replaceSection(agentsPath, claudePath, projectName);
    if (result === "changed") {
      warnings.push(
        "AGENTS.md changed while init ran and its Agent Office section was left alone; " +
          "rerun `office init`",
      );
    } else if (result !== "current") {
      replacedSection = result.replaced;
      actions.push("replaced the Agent Office section in AGENTS.md with the current wording");
    }
  }

  // 3. Point `CLAUDE.md` at `AGENTS.md` if `CLAUDE.md` does not exist yet.
  if (linkClaude && sectionPresent && linkOnce("AGENTS.md", claudePath)) actions.push("linked CLAUDE.md -> AGENTS.md");

  const alreadyInitialized = actions.length === 0 && sectionPresent;
  const linked = git.gitDir !== git.gitCommonDir && repoRoot !== worktreeRoot;
  if (linked && actions.length) {
    warnings.push(`${worktreeRoot} is a worktree of ${repoRoot}. Keep setup here, off the branch.`);
  }
  const where = linked ? worktreeRoot : repoRoot;
  const status = !sectionPresent
    ? `${projectName} (${where}) is not fully set up. See the warnings.`
    : alreadyInitialized
      ? `${projectName} (${where}) is already set up and linked.`
      : `set up ${projectName} (${where}) — ${actions.join(", ")}.`;
  const message = `Agent Office · ${status} ${LOCAL_SETUP}` +
    (replacedSection !== null ? " Read the new section. The old text is in `replaced_section`." : "");

  return {
    ok: true,
    project: repoRoot,
    name: projectName,
    worktree: worktreeRoot,
    already_initialized: alreadyInitialized,
    git_initialized: gitInitialized,
    actions,
    warnings,
    replaced_section: replacedSection,
    message,
  };
}
