"""Collect facts about a project folder, read-only.

Usage: python3 scan_repo.py <project_folder> [--out facts.json]

What it reads: manifest files (package.json, pyproject.toml, Cargo.toml,
composer.json, go.mod), the README, and source file names and lines that
define routes, CLI commands, pages and environment variable NAMES.
What it never does: read .env files, print secret values, change files,
or use the network.
"""
import json
import os
import re
import sys

SKIP_DIRS = {".git", "node_modules", "venv", ".venv", "env", "__pycache__", "dist",
             "build", ".next", ".nuxt", "out", "coverage", "target", "vendor",
             ".idea", ".vscode", "launch-kit", "readme-check", ".cache", ".turbo", ".svelte-kit"}
CODE_EXT = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".py", ".go", ".rb",
            ".php", ".rs", ".vue", ".svelte", ".java", ".kt", ".swift", ".cs"}
MAX_FILE_BYTES = 400_000
MAX_FILES = 4000

FRAMEWORKS = {
    "next": "Next.js", "react": "React", "vue": "Vue", "svelte": "Svelte",
    "@sveltejs/kit": "SvelteKit", "nuxt": "Nuxt", "astro": "Astro", "express": "Express",
    "fastify": "Fastify", "hono": "Hono", "@nestjs/core": "NestJS", "electron": "Electron",
    "react-native": "React Native", "expo": "Expo", "tailwindcss": "Tailwind CSS",
    "prisma": "Prisma", "@supabase/supabase-js": "Supabase", "firebase": "Firebase",
    "stripe": "Stripe", "openai": "OpenAI API", "@anthropic-ai/sdk": "Anthropic API",
    "django": "Django", "flask": "Flask", "fastapi": "FastAPI", "streamlit": "Streamlit",
    "click": "Click (CLI)", "typer": "Typer (CLI)", "anthropic": "Anthropic API",
    "langchain": "LangChain", "sqlalchemy": "SQLAlchemy", "pandas": "pandas",
}

ROUTE_PATTERNS = [
    (re.compile(r"""\b(?:app|router|server)\.(get|post|put|patch|delete)\(\s*['"`]([^'"`]+)"""), "http"),
    (re.compile(r"""@(?:app|router|bp|api)\.(get|post|put|patch|delete|route)\(\s*['"]([^'"]+)"""), "http"),
]
CLI_PATTERNS = [
    re.compile(r"""add_parser\(\s*['"]([\w-]+)"""),
    re.compile(r"""@(?:\w+\.)?command\(\s*(?:name\s*=\s*)?['"]([\w-]+)"""),
    re.compile(r"""\.command\(\s*['"]([\w-]+)"""),
]
# Only variable NAMES are collected (to list setup steps), never their values.
ENV_PATTERNS = [
    re.compile(r"process\.env\.([A-Z][A-Z0-9_]{2,})"),
    re.compile(r"""os\.environ(?:\.get)?\(?\[?\s*['"]([A-Z][A-Z0-9_]{2,})"""),
    re.compile(r"""getenv\(\s*['"]([A-Z][A-Z0-9_]{2,})"""),
    re.compile(r"import\.meta\.env\.([A-Z][A-Z0-9_]{2,})"),
    re.compile(r"""process\.env\[\s*['"]([A-Z][A-Z0-9_]{2,})"""),
    re.compile(r"""Getenv\(\s*"([A-Z][A-Z0-9_]{2,})"""),
    re.compile(r"""env::var\(\s*"([A-Z][A-Z0-9_]{2,})"""),
]
DECORATED_CMD = re.compile(r"@[\w.]*command\(\s*\)\s*\n(?:[ \t]*@.*\n)*[ \t]*def\s+(\w+)")
PLANNED = re.compile(r"\b(TODO|FIXME|coming soon|not yet implemented|NotImplementedError|WIP|roadmap)\b", re.I)
NEXT_HANDLER = re.compile(r"export\s+(?:async\s+)?function\s+(GET|POST|PUT|PATCH|DELETE)\b")


# Patterns below are used ONLY to blank out key-like text before it is stored (redaction).
SECRET_RE = re.compile(
    r"(?:sk|pk|rk)_(?:live|test)_\w+|gh[pousr]_\w{10,}|xox[abprs]-[\w-]+|AKIA[0-9A-Z]{12,}"
    r"|://[^/\s:@]+:[^/\s@]+@|eyJ[\w-]{10,}\.[\w-]{10,}|\b[A-Za-z0-9_\-]{32,}\b")
QUOTED_RE = re.compile(r"""(['"`])[^'"`\s]{16,}\1""")  # quoted token-like strings (no spaces)


def redact(text):
    """Remove anything that looks like a key, token or password before storing text."""
    text = SECRET_RE.sub("[redacted]", text)
    return QUOTED_RE.sub(lambda m: m.group(1) + "..." + m.group(1), text)


def read(path, limit=MAX_FILE_BYTES):
    try:
        if os.path.getsize(path) > limit:
            return ""
        with open(path, encoding="utf-8-sig", errors="ignore") as f:
            return f.read()
    except OSError:
        return ""


def rel(root, path):
    return os.path.relpath(path, root).replace(os.sep, "/")


def manifest_info(root):
    info = {"name": None, "description": None, "version": None, "license": None,
            "homepage": None, "dependencies": [], "scripts": {}, "bin": [], "manifests": []}
    pj = os.path.join(root, "package.json")
    if os.path.isfile(pj):
        try:
            d = json.loads(read(pj))
            info["manifests"].append("package.json")
            for k in ("name", "description", "version", "license", "homepage"):
                info[k] = info[k] or d.get(k)
            deps = list((d.get("dependencies") or {}).keys()) + list((d.get("devDependencies") or {}).keys())
            info["dependencies"] += deps
            info["scripts"] = d.get("scripts") or {}
            b = d.get("bin")
            info["bin"] += list(b.keys()) if isinstance(b, dict) else ([d.get("name")] if b else [])
        except ValueError:
            pass
    pp = os.path.join(root, "pyproject.toml")
    if os.path.isfile(pp):
        t = read(pp)
        info["manifests"].append("pyproject.toml")
        for k in ("name", "description", "version"):
            m = re.search(rf'^\s*{k}\s*=\s*"([^"]+)"', t, re.M)
            if m and not info[k]:
                info[k] = m.group(1)
        m = re.search(r'^\s*license\s*=\s*(?:\{\s*text\s*=\s*)?"([^"]+)"', t, re.M)
        if m and not info["license"]:
            info["license"] = m.group(1)
        parsed = None
        try:
            import tomllib
            parsed = tomllib.loads(t)
        except Exception:
            parsed = None
        dm = None if parsed else re.search(r"dependencies\s*=\s*\[(.*?)\]\s*$", t, re.S | re.M)
        if parsed:
            proj = parsed.get("project", {})
            info["dependencies"] += [re.split(r"[<>=\[ ;~!]", x)[0] for x in proj.get("dependencies", [])]
            info["bin"] += list((proj.get("scripts") or {}).keys())
        if dm:
            info["dependencies"] += [re.split(r"[<>=\[ ;~!]", x.strip().strip("\"'"))[0]
                                     for x in dm.group(1).split(",") if x.strip().strip("\"'")]
        sm = re.search(r"\[project\.scripts\](.*?)(\n\[|\Z)", t, re.S)
        if sm:
            info["bin"] += re.findall(r'^\s*([\w-]+)\s*=', sm.group(1), re.M)
    rq = os.path.join(root, "requirements.txt")
    if os.path.isfile(rq):
        info["manifests"].append("requirements.txt")
        info["dependencies"] += [re.split(r"[<>=\[ ;~!]", l.strip())[0] for l in read(rq).splitlines()
                                 if l.strip() and not l.startswith(("#", "-"))]
    for f in ("Cargo.toml", "go.mod", "composer.json", "Gemfile"):
        if os.path.isfile(os.path.join(root, f)):
            info["manifests"].append(f)
    for lf in ("LICENSE", "LICENSE.md", "LICENSE.txt"):
        p = os.path.join(root, lf)
        if os.path.isfile(p) and not info["license"]:
            first = read(p).strip().splitlines()[:1]
            info["license"] = (first[0][:60] if first else "see " + lf)
    info["dependencies"] = sorted({d.lower() for d in info["dependencies"] if d})
    info["bin"] = list(dict.fromkeys(b for b in info["bin"] if b))
    return info


def find_readme(root):
    """README path relative to root: case-insensitive, also .github/ and docs/ (GitHub renders those)."""
    for folder in ("", ".github", "docs"):
        d = os.path.join(root, folder)
        if not os.path.isdir(d):
            continue
        names = sorted(os.listdir(d), key=lambda n: (not n.lower().endswith(".md"), n))
        for n in names:
            if n.lower() in ("readme.md", "readme.markdown", "readme.rst", "readme.txt", "readme") \
                    and os.path.isfile(os.path.join(d, n)):
                return os.path.join(folder, n).replace(os.sep, "/") if folder else n
    return None


def readme_info(root, name=None):
    name = name or find_readme(root)
    if name and os.path.isfile(os.path.join(root, name)):
        t = read(os.path.join(root, name))
        # drop fenced code blocks so "# comments" in examples aren't read as headings
        lines, fence = [], False
        for l in t.splitlines():
            if l.lstrip().startswith(("```", "~~~")):
                fence = not fence
                lines.append("")
                continue
            lines.append("" if fence else l)
        headings = [l.strip("# ").strip() for l in lines if re.match(r"^#{1,6}\s", l)][:30]
        body = "\n".join("" if re.match(r"^#{1,6}\s", l) else l for l in lines)
        paras = [b.strip() for b in re.split(r"\n\s*\n", body)
                 if b.strip() and not b.strip().startswith(("!", "[", "<", "|"))]
        claims, in_feat = [], False
        for l in lines:
            if re.match(r"^#{1,6}\s", l):
                in_feat = bool(re.search(r"feature|what it does|why|highlights|capabilit", l, re.I))
                continue
            if in_feat and re.match(r"\s*[-*+]\s+\S", l):
                claims.append(re.sub(r"^\s*[-*+]\s+", "", l).strip())
        return {"file": name, "headings": [redact(h) for h in headings],
                "intro": redact(paras[0][:600]) if paras else "",
                "feature_claims": [redact(c) for c in claims[:40]],
                "planned_lines": [redact(l.strip()) for l in lines if PLANNED.search(l)][:20]}
    return {"file": None, "headings": [], "intro": "", "feature_claims": [], "planned_lines": []}


def walk_code(root):
    routes, clis, envs, pages, planned, files, large = [], [], {}, [], [], [], []
    count, truncated = 0, False
    for d, dirs, fs in os.walk(root):
        if truncated:
            break
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.startswith(".")]
        for f in fs:
            if f.startswith(".env"):
                continue
            test_file = bool(re.search(r"(^|/)(tests?|__tests__|spec)/|(_test|\.test|\.spec)\.", rel(root, os.path.join(d, f))))
            p = os.path.join(d, f)
            r = rel(root, p)
            ext = os.path.splitext(f)[1].lower()
            if ext not in CODE_EXT:
                continue
            count += 1
            if count > MAX_FILES:
                truncated = True
                break
            if os.path.getsize(p) > MAX_FILE_BYTES:
                large.append(r)
                continue
            files.append(r)
            # file-based pages (Next.js app/pages, SvelteKit, Nuxt, Astro)
            if re.search(r"(^|/)(app|pages|src/routes|src/pages)/", r) and re.search(
                    r"(page|index|\+page)\.(tsx|jsx|ts|js|vue|svelte|astro)$|^pages/.+\.(tsx|jsx|vue)$", r):
                pages.append(r)
            t = read(p)
            if not t:
                continue
            for m in DECORATED_CMD.finditer(t):
                ln = t[:m.start()].count("\n") + 1
                clis.append({"command": m.group(1).replace("_", "-"), "file": f"{r}:{ln}"})
            is_next_route = re.search(r"(^|/)app/(.+/)?route\.(ts|js)$", r)
            for i, line in enumerate(t.splitlines(), 1):
                if is_next_route:
                    for m in NEXT_HANDLER.finditer(line):
                        api = "/" + re.sub(r"(^|.*/)app/|/?route\.(ts|js)$", "", r)
                        routes.append({"method": m.group(1), "path": api, "file": f"{r}:{i}"})
                for pat, kind in ROUTE_PATTERNS:
                    for m in pat.finditer(line):
                        routes.append({"method": m.group(1).upper(), "path": m.group(2), "file": f"{r}:{i}"})
                for pat in CLI_PATTERNS:
                    for m in pat.finditer(line):
                        clis.append({"command": m.group(1), "file": f"{r}:{i}"})
                for pat in ([] if test_file else ENV_PATTERNS):
                    for m in pat.finditer(line):
                        envs.setdefault(m.group(1), f"{r}:{i}")
                if PLANNED.search(line) and len(planned) < 30:
                    planned.append({"text": redact(line.strip())[:140], "file": f"{r}:{i}"})
    return {"code_files": len(files), "sample_files": files[:80], "pages": pages[:60],
            "routes": routes[:80], "cli_commands": clis[:40],
            "env_var_names": [{"name": k, "file": v} for k, v in list(envs.items())[:40]],
            "planned_or_todo": planned, "skipped_large_files": large[:20],
            "truncated": truncated}


def nested_dependencies(root):
    """Dependencies from manifests in subfolders (monorepos), up to 3 levels deep."""
    deps = set()
    for d, dirs, fs in os.walk(root):
        depth = os.path.relpath(d, root).count(os.sep) + (0 if d == root else 1)
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.startswith(".")] if depth < 3 else []
        if d == root:
            continue
        if "package.json" in fs:
            try:
                j = json.loads(read(os.path.join(d, "package.json")))
                deps |= set((j.get("dependencies") or {}).keys()) | set((j.get("devDependencies") or {}).keys())
            except ValueError:
                pass
    return {x.lower() for x in deps}


def main():
    import argparse
    ap = argparse.ArgumentParser(description="Collect facts about a project folder (read-only).")
    ap.add_argument("folder")
    ap.add_argument("--out", help="write JSON here instead of printing it")
    a = ap.parse_args()
    root = os.path.abspath(a.folder)
    if not os.path.isdir(root):
        print(f"ERROR: not a folder: {root}")
        sys.exit(1)
    m = manifest_info(root)
    all_deps = set(m["dependencies"]) | nested_dependencies(root)
    stack = sorted({FRAMEWORKS[d] for d in all_deps if d in FRAMEWORKS})
    facts = {"project_folder": os.path.basename(root), "manifest": m, "stack": stack,
             "readme": readme_info(root), "code": walk_code(root),
             "note": "Facts only. Every verified README claim must point to a file listed here or read by the agent."}
    out = json.dumps(facts, indent=2, ensure_ascii=False)
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(out)
        c = facts["code"]
        print(f"Wrote {a.out}: {c['code_files']} code files, {len(c['routes'])} routes, "
              f"{len(c['pages'])} pages, {len(c['cli_commands'])} CLI commands, "
              f"{len(facts['readme']['feature_claims'])} README feature claims"
              + (", file limit reached (scan truncated)" if c["truncated"] else "") + ".")
    else:
        print(out)


if __name__ == "__main__":
    main()
