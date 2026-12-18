import { afterEach, beforeEach, expect, test } from "bun:test";
import { existsSync, mkdtempSync, readFileSync, readdirSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { ROOT } from "../src/paths";

const script = join(ROOT, "skills/thread-avatar/avatar.py");
let home: string;

beforeEach(() => {
  home = mkdtempSync(join(tmpdir(), "office avatar "));
});
afterEach(() => rmSync(home, { recursive: true, force: true }));

async function run(...args: string[]) {
  // No installed packages, no Office database or live daemon needed.
  const proc = Bun.spawn(["python3", "-S", script, ...args], {
    env: { ...process.env, OFFICE_HOME: home }, stdout: "pipe", stderr: "pipe",
  });
  const output = await new Response(proc.stdout).text();
  if (await proc.exited) throw new Error(await new Response(proc.stderr).text());
  return output.trim();
}

test("avatar lookup is read-only, opaque and stable across concurrent writers and later runs", async () => {
  const key = "tool:../../a thread";
  expect(await run(key)).toBe("");
  expect(readdirSync(home)).toEqual([]);
  const paths = await Promise.all(["owl", "sprout", "planet"].map(motif => run(key, "--emblem", motif)));
  const [path] = paths;
  expect(new Set(paths).size).toBe(1);
  expect(dirname(path)).toBe(join(home, "avatars"));
  expect(path).not.toContain("a thread");
  const bytes = readFileSync(path);
  expect(bytes.subarray(1, 4).toString()).toBe("PNG");
  expect(bytes.readUInt32BE(16)).toBe(128);
  expect(bytes.readUInt32BE(20)).toBe(128);
  expect(bytes[25]).toBe(6); // RGBA
  expect(await run(key)).toBe(path);
  expect(await run(key, "--image", "/no/such/image")).toBe(path);
  expect(readFileSync(path)).toEqual(bytes);
  expect(readdirSync(dirname(path))).toHaveLength(1);
  expect(await run("other:" + key, "--emblem", "owl")).not.toBe(path);
});

test("offline geometric avatars work without Pillow and vary by key", async () => {
  const first = await run("t3:thread-alpha", "--offline");
  const second = await run("t3:thread-beta", "--offline");
  expect(first).not.toBe(second);
  const a = readFileSync(first);
  const b = readFileSync(second);
  expect(a.subarray(1, 4).toString()).toBe("PNG");
  expect(a.readUInt32BE(16)).toBe(128);
  expect(a.readUInt32BE(20)).toBe(128);
  expect(a[25]).toBe(6); // RGBA
  expect(a.equals(b)).toBe(false);
  expect(await run("t3:thread-alpha")).toBe(first);
});

test("a missing image never publishes a blank avatar", async () => {
  await expect(run("fresh", "--image", "/missing")).rejects.toThrow("Pillow");
  expect(existsSync(join(home, "avatars"))).toBe(false);
});

const pillow = Bun.spawnSync(["python3", "-c", "import PIL.Image"]).exitCode === 0;
test.skipIf(!pillow)("import a wide picture, preserve alpha, round corners and leave the input alone", () => {
  const code = `
from PIL import Image
import pathlib, subprocess, sys
original = pathlib.Path("original.png")
im = Image.new("RGBA", (512, 256), "red")
im.paste((20, 80, 210, 128), (128, 0, 384, 256))
im.save(original)
before = original.read_bytes()
path = subprocess.check_output([sys.executable, sys.argv[1], "art", "--image", str(original)], text=True).strip()
assert original.read_bytes() == before
with Image.open(path) as out:
    assert out.mode == "RGBA" and out.size == (128, 128)
    assert out.getpixel((0, 0))[3] == 0
    assert out.getpixel((64, 64))[3] == 128
    assert out.getpixel((10, 64))[2] > 200
`;
  const result = Bun.spawnSync(["python3", "-c", code, script], {
    cwd: home, env: { ...process.env, OFFICE_HOME: home },
  });
  expect(result.stderr.toString()).toBe("");
  expect(result.exitCode).toBe(0);
});
