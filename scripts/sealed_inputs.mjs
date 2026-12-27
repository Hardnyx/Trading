// Inputs of a sealed record, recovered from Git: the commit that added the record,
// the version of a file whose bytes have the sealed SHA-256, and a folder as it was
// in a given commit. Tests that recompute sealed records use these; they need the
// full Git history, which the CI checkout keeps. Shared by tests and audits.
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";

const ROOT = new URL("../", import.meta.url);
const git = (...args) => execFileSync("git", args, { cwd: ROOT, maxBuffer: 1 << 30 });
const sha = bytes => createHash("sha256").update(bytes).digest("hex");

/** The commit that added a tracked file. */
export function addingCommit(file) {
  const commit = git("log", "--diff-filter=A", "--format=%H", "--", file).toString().trim().split("\n").at(-1);
  if (!/^[0-9a-f]{40}$/.test(commit || "")) throw Error(`No commit adds ${file}: the test needs the Git history`);
  return commit;
}

/** A bare date as its first instant in UTC: git reads a bare date as that day at the current time of day. */
export const fromMidnight = since => /^\d{4}-\d{2}-\d{2}$/.test(since) ? `${since}T00:00:00Z` : since;

/** The bytes of `path` with SHA-256 `digest`: in `commit`, else in the first commit since `since` that has them. */
export function versionWithHash(path, digest, commit, since) {
  const later = git("log", "--reverse", "--format=%H", `--since=${fromMidnight(since)}`, "--", path).toString().trim().split("\n").filter(Boolean);
  for (const candidate of [commit, ...later]) {
    const bytes = git("show", `${candidate}:${path}`);
    if (sha(bytes) === digest) return bytes;
  }
  throw Error(`${path} with SHA-256 ${digest} is not in the Git history`);
}

/** A copy of `folder` as it was in `commit`, under a new temporary directory. */
export function folderAt(commit, folder) {
  const root = mkdtempSync(join(tmpdir(), "sealed-inputs-"));
  for (const file of git("ls-tree", "-r", "--name-only", commit, "--", folder).toString().trim().split("\n").filter(Boolean)) {
    mkdirSync(join(root, dirname(file)), { recursive: true });
    writeFileSync(join(root, file), git("show", `${commit}:${file}`));
  }
  return { root, path: join(root, folder) };
}
