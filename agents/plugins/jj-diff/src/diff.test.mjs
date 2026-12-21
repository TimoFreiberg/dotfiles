import { resolve } from "node:path";
import { describe, expect, test } from "bun:test";
import { loadJjDiff, parseGitDiff, renderView, unquoteGitPath } from "./diff.mjs";

const DOTFILES_ROOT = resolve(import.meta.dir, "../../../..");

describe("unquoteGitPath", () => {
  test("passes plain paths through including trailing whitespace", () => {
    expect(unquoteGitPath("src/foo bar.rs ")).toBe("src/foo bar.rs ");
  });

  test("decodes UTF-8 octal escapes, quotes, and supplementary code points", () => {
    expect(unquoteGitPath('"dir/caf\\303\\251 😀 \\"1\\".txt"')).toBe('dir/café 😀 "1".txt');
  });
});

describe("parseGitDiff", () => {
  test("handles quoted paths with spaces and non-ASCII", () => {
    const diff = [
      'diff --git "a/dir/caf\\303\\251.txt" "b/dir/caf\\303\\251.txt"',
      '--- "a/dir/caf\\303\\251.txt"',
      '+++ "b/dir/caf\\303\\251.txt"',
      "@@ -1 +1 @@",
      "-old",
      "+new",
    ].join("\n");
    const files = parseGitDiff(diff);
    expect(files).toHaveLength(1);
    expect(files[0].path).toBe("dir/café.txt");
    expect(files[0].additions).toBe(1);
    expect(files[0].deletions).toBe(1);
  });

  test("handles deleted path containing ' b/' unambiguously", () => {
    const diff = [
      "diff --git a/dir b/foo b/dir b/foo",
      "deleted file mode 100644",
      "--- a/dir b/foo",
      "+++ /dev/null",
      "@@ -1 +0,0 @@",
      "-gone",
    ].join("\n");
    const files = parseGitDiff(diff);
    expect(files).toHaveLength(1);
    expect(files[0].status).toBe("D");
    expect(files[0].path).toBe("dir b/foo");
  });

  test("handles pure rename, pure copy, mode change, and binary files", () => {
    const diff = [
      "diff --git a/old.rs b/new.rs",
      "similarity index 100%",
      "rename from old.rs",
      "rename to new.rs",
      "diff --git a/src.rs b/dup.rs",
      "similarity index 100%",
      "copy from src.rs",
      "copy to dup.rs",
      "diff --git a/run.sh b/run.sh",
      "old mode 100644",
      "new mode 100755",
      "diff --git a/img.png b/img.png",
      "new file mode 100644",
      "Binary files /dev/null and b/img.png differ",
    ].join("\n");
    const files = parseGitDiff(diff);
    expect(files.map((f) => [f.status, f.path, f.isBinary, f.modeChanged])).toEqual([
      ["R", "new.rs", false, false],
      ["C", "dup.rs", false, false],
      ["M", "run.sh", false, true],
      ["A", "img.png", true, false],
    ]);
  });
});

describe("loadJjDiff and renderView", () => {
  test("rejects incomplete or conflicting endpoint arguments", async () => {
    await expect(loadJjDiff({ repo: ".", from: "@-" })).rejects.toThrow("Both `from` and `to`");
    await expect(loadJjDiff({ repo: ".", range: "@-", from: "@--", to: "@-" })).rejects.toThrow(
      "not both"
    );
  });

  test("returns consistent shape on renderView cache hit", async () => {
    const entry = await loadJjDiff({ repo: DOTFILES_ROOT, range: "@-" });
    const first = await renderView(entry, "all", "unified");
    const second = await renderView(entry, "all", "unified");
    expect(first).toBe(second);
    expect(first.viewId).toBe("all");
    expect(Array.isArray(first.files)).toBe(true);
  });
});
