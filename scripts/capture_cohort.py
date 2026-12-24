"""Code cohort of the monthly full-engine capture: the modules it loads.

A capture records the hash of every module it loads, found by following the
static imports of its two entry scripts. Code it does not load (the interface,
the web workers, other pages) cannot change a captured forecast, so changing
it does not start another cohort. The repository owner delegated this choice
on 24-dic-2026, before the first capture. captureModules in
capture_full_engine_origin.mjs applies the same rule; tests compare both on
this repository and compare the result with the modules Node itself loads.

The walk fails closed when a module loads code at run time, imports a package
or a path outside the cohort paths, or cannot be read, because the cohort
could then miss code that runs.
"""
import posixpath
import re

ENTRIES = ("scripts/capture_full_engine_origin.mjs", "scripts/seal_forecast.mjs")
STATIC_IMPORT = re.compile(
    r"""(?:^|[;\s])(?:import|export)\s[^'"]*?[\s}*]from\s*['"]([^'"]+)['"]"""
    r"""|(?:^|[;\s])import\s*['"]([^'"]+)['"]""")
RUNTIME_LOAD = re.compile(
    r"\bimport\s*\(|\bnew\s+Worker\s*\(|\bimportScripts\s*\(|\bcreateRequire\b|\beval\s*\("
    r"|\bnew\s+Function\s*\(|\bWebAssembly\b"
    r"|node:(?:worker_threads|child_process|vm|module|wasi|inspector)\b")
COHORT_PATH = re.compile(r"scripts/[\w.-]+\.mjs|dist/assets/js/[\w/.-]+\.mjs")


def cohort_path(path):
    """Whether a code cohort may list this path: a capture script or an engine module."""
    return COHORT_PATH.fullmatch(path) is not None and ".." not in path.split("/")


def capture_modules(read):
    """Sorted paths of every module the capture loads; read(path) returns a module's text."""
    seen, pending = set(), list(ENTRIES)
    while pending:
        path = pending.pop()
        if path in seen:
            continue
        seen.add(path)
        try:
            text = read(path)
        except OSError as error:
            raise ValueError(f"{path} is imported by the capture but cannot be read") from error
        if RUNTIME_LOAD.search(text):
            raise ValueError(f"{path} loads code at run time")
        for match in STATIC_IMPORT.finditer(text):
            spec = re.sub(r"[?#].*$", "", match.group(1) or match.group(2))
            if spec.startswith("node:"):
                continue
            if not spec.startswith(("./", "../")):
                raise ValueError(f"{path} imports a package: {spec}")
            child = posixpath.normpath(posixpath.join(posixpath.dirname(path), spec))
            if not cohort_path(child):
                raise ValueError(f"{path} imports a module outside the code cohort paths: {child}")
            pending.append(child)
    return sorted(seen)
