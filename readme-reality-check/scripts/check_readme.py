"""Mechanical README checks against the project. Read-only, no network.

Usage: python3 check_readme.py <project_folder> [--readme path/to/README.md]

Every line it prints is a LEAD for the agent to confirm in the named file,
not a verdict. It looks for:
- links and images that point to project files that don't exist
- run commands in code blocks that point to package scripts, Python modules
  or CLI subcommands the project doesn't have
- environment variable names the code reads but the README never mentions,
  and names in the README the code never reads (names only, never values)
- the license in the README's License section/badges vs the manifest or LICENSE file
- CLI subcommands the code defines that the README never mentions
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scan_repo  # noqa: E402  (same folder)

LINK_RE = re.compile(r"!?\[[^\]]*\]\(\s*<?([^)>]+?)>?(?:\s+[\"'][^\"']*[\"'])?\s*\)")
REF_LINK_RE = re.compile(r"^\s*\[[^\]]+\]:\s*<?(\S+?)>?(?:\s|$)", re.M)
HTML_SRC_RE = re.compile(r"""(?:src|href)=["']([^"']+)["']""")
INLINE_RE = re.compile(r"`([^`\n]+)`")
CAPS_RE = re.compile(r"\b[A-Z][A-Z0-9_]{2,}\b")
STANDARD_ENV = {"NODE_ENV", "CI", "HOME", "PATH", "PWD", "USER", "SHELL", "TERM", "LANG", "TZ",
                "TMPDIR", "DEBUG", "PORT", "HOST", "HOSTNAME", "VERCEL", "NETLIFY", "GITHUB_ACTIONS",
                "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "PYTHONPATH", "VIRTUAL_ENV"}
PM_BUILTINS = {"install", "add", "dlx", "create", "i", "init", "workspace", "workspaces",
               "global", "remove", "rm", "up", "upgrade", "update", "why", "link", "audit",
               "outdated", "config", "cache", "set", "store", "import", "ci", "publish", "pack",
               "list", "ls", "info", "help", "x", "test", "start"}
LICENSE_WORDS = [("agpl", r"\bagpl|affero"), ("lgpl", r"\blgpl|lesser general public"),
                 ("gpl3", r"\bgpl[- ]?v?3|gnu general public license[\s\S]{0,80}version 3"),
                 ("gpl2", r"\bgpl[- ]?v?2|gnu general public license[\s\S]{0,80}version 2"),
                 ("apache", r"\bapache"), ("mpl", r"\bmpl\b|mozilla public"),
                 ("unlicense", r"\bunlicense\b|free and unencumbered"),
                 ("cc0", r"\bcc0\b"), ("isc", r"\bisc\b"),
                 ("bsd", r"\bbsd\b|redistribution and use in source"),
                 ("mit", r"\bmit\b|permission is hereby granted, free of charge")]


def unquote(path):
    """Decode %20-style escapes in a link path (local helper, no network modules)."""
    return re.sub(r"%([0-9A-Fa-f]{2})", lambda m: chr(int(m.group(1), 16)), path)


def license_family(text):
    """Earliest-mentioned license family in text, or None."""
    best = None
    for key, rx in LICENSE_WORDS:
        m = re.search(rx, text, re.I)
        if m and (best is None or m.start() < best[0]):
            best = (m.start(), key)
    return best[1] if best else None


def strip_fences(text):
    out, fence = [], False
    for l in text.splitlines():
        if l.lstrip().startswith(("```", "~~~")):
            fence = not fence
            out.append("")
            continue
        out.append("" if fence else l)
    return "\n".join(out)


def code_blocks(text):
    blocks, cur, fence = [], [], False
    for l in text.splitlines():
        if l.lstrip().startswith(("```", "~~~")):
            if fence:
                blocks.append(cur)
                cur = []
            fence = not fence
            continue
        if fence:
            cur.append(l)
    return blocks


def all_scripts(root):
    """npm scripts from the root package.json and workspace package.json files (depth <= 3)."""
    scripts = {}
    for d, dirs, fs in os.walk(root):
        depth = os.path.relpath(d, root).count(os.sep) + (0 if d == root else 1)
        dirs[:] = [x for x in dirs if x not in scan_repo.SKIP_DIRS and not x.startswith(".")] if depth < 3 else []
        if "package.json" in fs:
            try:
                import json
                j = json.loads(scan_repo.read(os.path.join(d, "package.json")))
                for k in (j.get("scripts") or {}):
                    scripts.setdefault(k, os.path.relpath(d, root))
            except ValueError:
                pass
    return scripts


def main():
    ap = argparse.ArgumentParser(description="Mechanical README checks (read-only).")
    ap.add_argument("folder")
    ap.add_argument("--readme", help="README path relative to the project, if not found automatically")
    a = ap.parse_args()
    root = os.path.abspath(a.folder)
    if not os.path.isdir(root):
        print(f"ERROR: not a folder: {root}")
        sys.exit(1)
    name = a.readme or scan_repo.find_readme(root)
    if not name or not os.path.isfile(os.path.join(root, name)):
        print("== No README found. Nothing to compare; offer to draft one from the code.")
        sys.exit(0)
    rinfo = scan_repo.readme_info(root, name)
    text = scan_repo.read(os.path.join(root, name))
    prose = strip_fences(text)
    manifest = scan_repo.manifest_info(root)
    code = scan_repo.walk_code(root)
    issues, notes = [], []
    base = os.path.dirname(os.path.join(root, name))

    # 1. links and images to local files (outside code blocks)
    targets = LINK_RE.findall(prose) + REF_LINK_RE.findall(prose) + HTML_SRC_RE.findall(prose)
    for t in targets:
        t = t.strip()
        if re.match(r"^(https?:|mailto:|#|data:|tel:|//|javascript:)", t, re.I) or "{" in t:
            continue
        path = unquote(t.split("#")[0].split("?")[0])
        if not path:
            continue
        full = os.path.normpath(os.path.join(root if path.startswith("/") else base, path.lstrip("/")))
        if not (full == root or full.startswith(root + os.sep)):
            notes.append(f"link points outside the project, not checked: {t} (often a GitHub-relative badge)")
            continue
        if not os.path.exists(full):
            issues.append(f"BROKEN LINK: {t} (file not found in the project)")
    ext = [t for t in targets if t.startswith(("http:", "https:"))]
    if ext:
        notes.append(f"{len(ext)} web links not checked (no network)")

    # 2. commands in code blocks and inline code
    scripts = all_scripts(root)
    bins = set(manifest.get("bin") or [])
    deps = {d.replace("-", "_").lower() for d in manifest.get("dependencies") or []}
    stdlib = set(getattr(sys, "stdlib_module_names", ()))
    clis = {c["command"] for c in code["cli_commands"]} - {"main", "cli", "app", "run"}
    cmds = []
    for block in code_blocks(text):
        cwd = ""
        for l in block:
            line = l.strip().lstrip("$>").strip()
            m = re.match(r"^cd\s+(\S+)", line)
            if m:
                cwd = os.path.normpath(os.path.join(cwd, m.group(1)))
                continue
            if line and not line.startswith("#"):
                cmds.append((cwd, line))
    cmds += [("", c.strip()) for c in INLINE_RE.findall(prose)]
    for cwd, line in cmds:
        m = re.match(r"^(?:npm run|pnpm run|yarn run|bun run|pnpm|yarn)\s+(\S+)", line)
        if m and scripts is not None:
            s = m.group(1)
            if not s.startswith("-") and s not in PM_BUILTINS and s not in scripts and os.path.isfile(os.path.join(root, "package.json")):
                issues.append(f"COMMAND: `{line}`: no \"{s}\" script in any package.json (has: {', '.join(sorted(scripts)) or 'none'})")
        m = re.match(r"^(?:python3?(?:\.\d+)?|py)\s+-m\s+([\w.]+)", line)
        if m:
            top = m.group(1).split(".")[0]
            if top not in stdlib and top.lower() not in deps and top not in ("pip", "venv", "pytest", "build", "twine"):
                rels = [m.group(1).replace(".", "/") + s for s in (".py", "", "/__main__.py")]
                roots = [os.path.join(root, cwd), os.path.join(root, cwd, "src"), root, os.path.join(root, "src")]
                if not any(os.path.exists(os.path.join(r, p)) for r in roots for p in rels):
                    notes.append(f"`{line}`: {m.group(1)} is not in the project or its listed dependencies (fine if users install it separately; otherwise add it to the requirements)")
        for b in bins:
            if line.startswith(b + " ") and clis:
                sub = line.split()[1]
                if not re.match(r"^[-<\[{./~]", sub) and "." not in sub and "/" not in sub and sub not in clis:
                    issues.append(f"CLI: `{line}`: the code defines no '{sub}' command (has: {', '.join(sorted(clis))})")
    if len(clis) > 1:
        missing = [c for c in sorted(clis) if not re.search(rf"\b{re.escape(c)}\b", text)]
        if missing:
            issues.append("UNDOCUMENTED COMMANDS: the code defines " + ", ".join(missing) + " but the README never mentions them")

    # 3. environment variables (names only)
    used = {e["name"]: e["file"] for e in code["env_var_names"]}
    documented = set(CAPS_RE.findall(text))
    examples = []
    for d, dirs, fs in os.walk(root):
        dirs[:] = [x for x in dirs if x not in scan_repo.SKIP_DIRS and not x.startswith(".")]
        for f in fs:
            if f in (".env.example", ".env.sample", ".env.template", "env.example"):
                examples.append(os.path.relpath(os.path.join(d, f), root))
                documented |= set(re.findall(r"^\s*([A-Z][A-Z0-9_]{2,})\s*=", scan_repo.read(os.path.join(d, f)), re.M))
    for n in sorted(set(used) - documented - STANDARD_ENV):
        issues.append(f"ENV MISSING FROM DOCS: {n} is read in {used[n]} but not in the README" + (f" or {', '.join(examples)}" if examples else ""))
    for n in sorted(set(re.findall(r"\b([A-Z][A-Z0-9]*_[A-Z0-9_]{2,})\s*=", text)) | {c for c in INLINE_RE.findall(text) if re.fullmatch(r"[A-Z][A-Z0-9]*_[A-Z0-9_]{2,}", c)}):
        if n not in used and n not in STANDARD_ENV:
            notes.append(f"ENV in README but not found in code: {n} (maybe outdated, or read under another name)")

    # 4. license: only the License section and badges
    sec = re.search(r"^#{1,6}\s*licen[cs]e\b.*?$(.*?)(?=^#{1,6}\s|\Z)", prose, re.I | re.M | re.S)
    badge = " ".join(re.findall(r"!\[[^\]]*licen[cs]e[^\]]*\]\([^)]*\)", prose, re.I))
    readme_lic = license_family((sec.group(1) if sec else "") + " " + badge)
    actual = None
    for lf in ("LICENSE", "LICENSE.md", "LICENSE.txt", "COPYING", "LICENCE"):
        p = os.path.join(root, lf)
        if os.path.isfile(p):
            actual = license_family("\n".join(scan_repo.read(p).splitlines()[:25]))
            break
    actual = actual or license_family(manifest.get("license") or "")
    has_file = any(os.path.isfile(os.path.join(root, f)) for f in ("LICENSE", "LICENSE.md", "LICENSE.txt", "COPYING", "LICENCE"))
    if readme_lic and actual and readme_lic != actual:
        issues.append(f"LICENSE: README says {readme_lic}, manifest/LICENSE says {actual}")
    elif readme_lic and not actual:
        issues.append(f"LICENSE: README says {readme_lic}, but there is no LICENSE file or license field")
    elif actual and not readme_lic:
        notes.append(f"License ({actual}) is not mentioned in a License section of the README")
    if (readme_lic or actual) and not has_file:
        notes.append("No LICENSE file in the project root")

    print(f"== README: {name}")
    if code.get("truncated"):
        print("== WARNING: the scan hit its file limit; 'missing' and 'not found' results are from a partial scan")
    print(f"== Leads: mechanical issues ({len(issues)}). Confirm each in the named file before reporting it.")
    for i in issues:
        print("  -", scan_repo.redact(i))
    print(f"== Notes ({len(notes)})")
    for n in notes:
        print("  -", scan_repo.redact(n))
    print(f"== Feature claims to verify by reading code ({len(rinfo['feature_claims'])})")
    for c in rinfo["feature_claims"]:
        print("  -", c)
    print("== Intro sentence (check every claim in it too)")
    print("  ", rinfo["intro"] or "(none)")
    if code["planned_or_todo"]:
        print("== TODO / planned lines in code")
        for p in code["planned_or_todo"][:15]:
            print(f"  - {p['file']}: {p['text']}")


if __name__ == "__main__":
    main()
