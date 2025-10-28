#!/usr/bin/env python3
"""
repo_to_portfolio_object.py

Usage:
    python repo_to_portfolio_object.py https://github.com/owner/repo
    python repo_to_portfolio_object.py owner/repo

Environment:
    GITHUB_TOKEN          optional, reduces GitHub rate limits
    OPENROUTER_API_KEY    optional, if present the script will call OpenRouter to improve formatting/text
    OPENROUTER_MODEL      optional, default "gpt-4o-mini" (change as needed)

Output:
    Prints a JavaScript-style object like:
    {
      id: "6",
      title: "Arcade3in1",
      description: "...",
      image: "/arcade3in1-cover.jpg",
      images: [ "/arcade3in1-cover.jpg", ... ],
      category: "Game Development",
      technologies: ["C++", "OpenGL", "GLUT"],
      github: "https://github.com/owner/repo",
      link: "https://example.com/live"
    }
"""
import base64
import json
import os
import re
import sys
import hashlib
from typing import List, Dict, Optional
import requests

GITHUB_API = "https://api.github.com"

# ---------- Helpers ----------
def parse_repo_input(s: str):
    """
    Accepts:
      - https://github.com/owner/repo
      - git@github.com:owner/repo.git
      - owner/repo
    Returns (owner, repo)
    """
    s = s.strip()
    if s.startswith("git@"):
        s = s.split(":")[-1]
    if s.startswith("https://") or s.startswith("http://"):
        parts = s.rstrip("/").split("/")
        owner = parts[-2]
        repo = parts[-1].replace(".git", "")
        return owner, repo
    if "/" in s:
        owner, repo = s.split("/")[:2]
        repo = repo.replace(".git","")
        return owner, repo
    raise ValueError("Couldn't parse repo input. Provide https://github.com/owner/repo or owner/repo")

def gh_get(path: str, params=None):
    """Simple GitHub GET with optional token"""
    headers = {"Accept": "application/vnd.github.v3+json"}
    token = os.getenv("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"token {token}"
    url = f"{GITHUB_API}{path}"
    resp = requests.get(url, headers=headers, params=params or {})
    resp.raise_for_status()
    return resp.json()

def decode_base64(b64: str) -> str:
    return base64.b64decode(b64).decode("utf-8", errors="replace")

def short_hash(s: str, length=6):
    return hashlib.sha1(s.encode()).hexdigest()[:length]

# ---------- Heuristics ----------
def extract_title_and_description(repo_json: dict, readme_text: Optional[str]):
    # Title: repo name (nicely formatted) or first H1 in README
    title = repo_json.get("name", "Unknown").replace("-", " ").replace("_", " ").strip()
    if readme_text:
        # try to find first markdown H1 or first line of README
        m = re.search(r'^\s*#\s+(.+)', readme_text, re.MULTILINE)
        if m:
            title = m.group(1).strip()
    # Description: repo description -> first paragraph of README -> fallback
    desc = repo_json.get("description") or ""
    if not desc and readme_text:
        # get first non-empty paragraph
        paras = [p.strip() for p in re.split(r'\n\s*\n', readme_text) if p.strip()]
        if paras:
            # strip markdown headings and badges from first paragraph
            txt = re.sub(r'!\[.*?\]\(.*?\)', '', paras[0])
            txt = re.sub(r'\[!\[.*?\]\(.*?\)\]\(.*?\)', '', txt)
            txt = re.sub(r'#.*', '', txt).strip()
            desc = txt
    if not desc:
        desc = f"{title} — repository"
    return title, desc

def detect_images_from_tree(tree_files: List[dict], repo_name: str):
    img_exts = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg")
    images = []
    for f in tree_files:
        path = f.get("path","").lower()
        if path.endswith(img_exts):
            images.append("/" + f.get("path",""))
    # de-duplicate and prefer those in docs/ or assets/ or images/ or root README images
    # return up to 3
    images = list(dict.fromkeys(images))
    if not images:
        # fallback cover names
        images = [f"/{repo_name}-cover.jpg"]
    return images[:3]

def detect_technologies(repo_languages: Dict[str,int], tree_files: List[dict]):
    # Start with languages returned by GitHub
    techs = list(repo_languages.keys())
    # Look for common dependency files indicative of frameworks
    path_set = {f["path"].lower() for f in tree_files}
    detectors = {
        "package.json": lambda p: ["JavaScript", "Node.js", "npm"],
        "yarn.lock": lambda p: ["JavaScript","Yarn"],
        "pnpm-lock.yaml": lambda p: ["JavaScript","PNPM"],
        "requirements.txt": lambda p: ["Python"],
        "pyproject.toml": lambda p: ["Python"],
        "setup.py": lambda p: ["Python"],
        "Pipfile".lower(): lambda p: ["Python"],
        "Cargo.toml": lambda p: ["Rust"],
        "go.mod": lambda p: ["Go"],
        "pom.xml": lambda p: ["Java", "Maven"],
        "build.gradle": lambda p: ["Java","Gradle"],
        "CMakeLists.txt".lower(): lambda p: ["C/C++", "CMake"],
        ".csproj": lambda p: ["C#"],
        "Makefile".lower(): lambda p: ["Makefile"],
        "composer.json": lambda p: ["PHP","Composer"],
        "pubspec.yaml": lambda p: ["Dart","Flutter"]
    }
    for key, fn in detectors.items():
        if key.lower() in path_set:
            for t in fn(key):
                if t not in techs:
                    techs.append(t)
    # extra heuristics by scanning file extensions
    exts = {os.path.splitext(p)[1] for p in path_set}
    if ".tsx" in exts or ".jsx" in exts:
        if "React" not in techs:
            techs.append("React")
    if ".html" in exts and ("CSS" not in techs):
        techs.append("HTML/CSS")
    # Keep order, unique
    return list(dict.fromkeys(techs))

def categorize(technologies: List[str], repo_name: str):
    tset = set([t.lower() for t in technologies])
    # simple rules
    if any(x in tset for x in ("unity","unreal","opengl","c++","c/c++","glut","pygame","godot")) or "game" in repo_name.lower():
        return "Game Development"
    if "python" in tset and any(x in tset for x in ("tensorflow","pytorch","scikit-learn","numpy")):
        return "AI/ML"
    if "javascript" in tset or "react" in tset or "node.js" in tset:
        return "Web App"
    if "rust" in tset or "go" in tset or "java" in tset:
        return "Software"
    return "Project"

# ---------- Git tree fetch ----------
def get_repo_tree(owner: str, repo: str, default_branch: str):
    # get ref for branch to find commit sha
    ref = gh_get(f"/repos/{owner}/{repo}/git/refs/heads/{default_branch}")
    commit_sha = ref["object"]["sha"]
    commit = gh_get(f"/repos/{owner}/{repo}/git/commits/{commit_sha}")
    tree_sha = commit["tree"]["sha"]
    tree = gh_get(f"/repos/{owner}/{repo}/git/trees/{tree_sha}", params={"recursive": "1"})
    files = tree.get("tree", [])
    # filter only blobs (files)
    return [f for f in files if f.get("type") == "blob"]

# ---------- OpenRouter refine ----------
def openrouter_refine(payload: dict, api_key: str, model: str = "nvidia/nemotron-nano-9b-v2:free"):
    """
    Calls OpenRouter Chat Completions to produce a single JS object string.
    Returns the assistant text (string).
    """
    url = "https://openrouter.ai/api/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    # Create a prompt that instructs the model to output exact JS object (no extra text).
    prompt = f"""
You are a precise formatting assistant. A developer will provide raw metadata for a GitHub repository.
Return one JavaScript object (NOT JSON) using exactly these fields: id, title, description, image, images, category, technologies, github, link.
- id: short unique string in quotes.
- title: plain text only (no markdown).
- description: rewrite into a concise, professional summary that accurately reflects the project. Do not invent facts; use the provided metadata.
- image: a single string path; use the first image.
- images: JS array of strings.
- category: concise label from the context.
- technologies: JS array of strings.
- github: the repository URL from the payload.
- link: the provided public URL (payload.live_url) or an empty string if none.
Output ONLY the object. No code fences. No commentary.

Raw metadata:
{json.dumps(payload, indent=2)}
"""
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": "You are a JSON/JS object formatting assistant."},
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.0,
        "max_tokens": 400
    }
    resp = requests.post(url, headers=headers, json=body, timeout=60)
    resp.raise_for_status()
    j = resp.json()
    # OpenRouter mirrors OpenAI ChatCompletions output format
    # try multiple possible keys
    choices = j.get("choices") or j.get("result") or []
    if choices and isinstance(choices, list):
        # prefer message.content
        content = choices[0].get("message", {}).get("content") or choices[0].get("text") or ""
    else:
        content = j.get("choices", [{}])[0].get("message", {}).get("content", "")
    return content.strip()

# ---------- Main flow ----------
def build_portfolio_object(repo_input: str, use_openrouter=True):
    owner, repo = parse_repo_input(repo_input)
    repo_json = gh_get(f"/repos/{owner}/{repo}")
    default_branch = repo_json.get("default_branch", "main")

    # Get README (via API endpoint)
    readme_text = ""
    try:
        readme = gh_get(f"/repos/{owner}/{repo}/readme")
        readme_text = decode_base64(readme.get("content",""))
    except Exception:
        readme_text = ""

    # languages
    languages = gh_get(f"/repos/{owner}/{repo}/languages") or {}

    # tree (files)
    try:
        tree_files = get_repo_tree(owner, repo, default_branch)
    except Exception:
        # fallback: list contents of root only
        try:
            root = gh_get(f"/repos/{owner}/{repo}/contents")
            tree_files = [{"path": item["path"], "mode": item.get("mode",""), "type": "blob"} for item in root if item["type"]=="file"]
        except Exception:
            tree_files = []

    title, desc = extract_title_and_description(repo_json, readme_text)
    images = detect_images_from_tree(tree_files, repo)
    technologies = detect_technologies(languages, tree_files)
    category = categorize(technologies, repo)

    # Optional interactive customization (only when running in a terminal)
    live_url = ""
    desc_for_llm = desc
    try:
        if sys.stdin and sys.stdin.isatty():
            ans = input("Do you want to provide a custom description? (y/N): ").strip().lower()
            if ans in ("y", "yes"):
                new_desc = input("Enter new description: ").strip()
                if new_desc:
                    desc = new_desc
                    desc_for_llm = new_desc
            ans_live = input("Is this project live? (y/N): ").strip().lower()
            if ans_live in ("y", "yes"):
                live_candidate = input("Enter live URL: ").strip()
                if live_candidate:
                    live_url = live_candidate
    except EOFError:
        pass

    # Append live URL to the local description only (LLM will receive desc_for_llm separately)
    if live_url:
        if desc:
            desc = f"{desc} — Live: {live_url}"
        else:
            desc = f"Live: {live_url}"

    # create a short stable id
    id_str = short_hash(f"{owner}/{repo}")

    # raw payload for LLM
    payload = {
        "id": id_str,
        "repo": f"{owner}/{repo}",
        "name": title,
        "description_raw": desc_for_llm,
        "languages": list(languages.keys()),
        "detected_technologies": technologies,
        "images_found": images,
        "category_guess": category,
        "live_url": live_url,
        "repo_url": repo_json.get("html_url"),
    }

    # create default JS-style object (string) locally
    js_obj = (
        "{\n"
        f"  id: \"{id_str}\",\n"
        f"  title: \"{title}\",\n"
        f"  description: \"{desc}\",\n"
        f"  image: \"{images[0]}\",\n"
        f"  images: {json.dumps(images)},\n"
        f"  category: \"{category}\",\n"
        f"  technologies: {json.dumps(technologies)},\n"
        f"  github: \"{repo_json.get('html_url','')}\",\n"
        f"  link: \"{live_url}\"\n"
        "}"
    )

    # Optionally refine with OpenRouter
    # Prefer environment variables; fall back to provided defaults
    openrouter_key = os.getenv("OPENROUTER_API_KEY") or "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"
    models_env = os.getenv("OPENROUTER_MODEL") or "nvidia/nemotron-nano-9b-v2:free,openai/gpt-oss-20b:free"
    model_candidates = [m.strip() for m in models_env.split(",") if m.strip()]
    if use_openrouter and openrouter_key and model_candidates:
        for model in model_candidates:
            try:
                refined = openrouter_refine(payload, openrouter_key, model=model)
                # Heuristic: if refined looks like a JS object return it, else try next or fallback to local
                if refined.startswith("{") and "id:" in refined:
                    return refined
                else:
                    # sometimes model returns code fences; strip them if present
                    refined_strip = re.sub(r"^```(?:js)?\n", "", refined)
                    refined_strip = re.sub(r"\n```$", "", refined_strip)
                    if refined_strip.startswith("{") and "id:" in refined_strip:
                        return refined_strip
                    # otherwise, try next model
            except Exception as e:
                print(f"[warning] OpenRouter call failed for model '{model}': {e}. Trying next model...", file=sys.stderr)
                continue
        # If none of the models produced a valid object, fall back to local
        return js_obj
    else:
        # no OpenRouter config: return local object
        return js_obj

# ---------- CLI ----------
if __name__ == "__main__":
    if len(sys.argv) < 2:
        try:
            repo_in = input("Enter GitHub repo URL or owner/repo: ").strip()
        except EOFError:
            repo_in = ""
        if not repo_in:
            print("Usage: python repo_to_portfolio_object.py <github-repo-url-or-owner/repo>")
            sys.exit(1)
    else:
        repo_in = sys.argv[1]
    result = build_portfolio_object(repo_in, use_openrouter=True)
    print(result)
