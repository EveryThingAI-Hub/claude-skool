#!/usr/bin/env python3
"""
skool.py — Build your Skool community classroom from the CLI.

The official Skool API has no public docs and no first-party write tool.
This CLI gives you (and Claude Code) a clean way to discover your community,
list courses, create courses, and write lessons — using the same private
endpoints the Skool web app uses.

Auth: reads your auth_token from one of:
  1. SKOOL_TOKEN env var (preferred for CI / agents)
  2. ~/.config/skool-pp-cli/config.toml (set by `skool-pp-cli auth login --chrome`)
  3. ~/.config/claude-skool/token (plain file, single line)

Safety model (do not weaken):
  - Writes are DRY-RUN by default. Add --confirm to actually send.
  - No delete capability. Delete from Skool's UI by hand.
  - update-lesson refuses unless --expect-title matches the current title —
    you cannot accidentally overwrite the wrong live lesson.
"""

from __future__ import annotations
import argparse
import json
import os
import re
import sys
import urllib.request
import urllib.error
from typing import Any

API = "https://api2.skool.com"
WEB = "https://www.skool.com"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36")

# ----------------------------- auth ------------------------------------------

def load_token() -> str:
    """Return the cookie-formatted token string: 'auth_token=eyJ...'."""
    env = os.environ.get("SKOOL_TOKEN")
    if env:
        return env if env.startswith("auth_token=") else f"auth_token={env}"

    pp = os.path.expanduser("~/.config/skool-pp-cli/config.toml")
    if os.path.exists(pp):
        txt = open(pp).read()
        m = (re.search(r"access_token\s*=\s*'([^']+)'", txt)
             or re.search(r'access_token\s*=\s*"([^"]+)"', txt))
        if m:
            val = m.group(1)
            return val if val.startswith("auth_token=") else f"auth_token={val}"

    cs = os.path.expanduser("~/.config/claude-skool/token")
    if os.path.exists(cs):
        val = open(cs).read().strip()
        if val:
            return val if val.startswith("auth_token=") else f"auth_token={val}"

    sys.exit(
        "ERROR: no Skool token found.\n"
        "Pick one:\n"
        "  - export SKOOL_TOKEN=eyJ...    (paste your auth_token cookie value)\n"
        "  - skool-pp-cli auth login --chrome  (reads from Chrome automatically)\n"
        "  - echo 'auth_token=eyJ...' > ~/.config/claude-skool/token\n"
        "Get the cookie from Chrome DevTools > Application > Cookies > skool.com > auth_token"
    )

# ----------------------------- http ------------------------------------------

def req(method: str, path: str, token: str, body: dict | None = None
        ) -> tuple[int, str]:
    url = f"{API}{path}"
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(url, data=data, method=method)
    r.add_header("User-Agent", UA)
    r.add_header("Cookie", token)
    if data:
        r.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(r) as resp:
            return resp.status, resp.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def get_json(path: str, token: str) -> Any:
    status, resp = req("GET", path, token)
    if status != 200:
        sys.exit(f"GET {path} -> HTTP {status}\n{resp[:500]}")
    return json.loads(resp)

# --------------------------- markdown -> TipTap ------------------------------

def inline_to_tiptap(text: str) -> list[dict]:
    """Inline `code`, **bold**, [label](url) -> TipTap text nodes with marks."""
    pattern = re.compile(r"(`[^`]+`|\*\*[^*]+\*\*|\[[^\]]+\]\([^)]+\))")
    out = []
    for chunk in pattern.split(text):
        if not chunk:
            continue
        if chunk.startswith("`") and chunk.endswith("`"):
            out.append({"type": "text", "text": chunk[1:-1],
                        "marks": [{"type": "code"}]})
        elif chunk.startswith("**") and chunk.endswith("**"):
            out.append({"type": "text", "text": chunk[2:-2],
                        "marks": [{"type": "bold"}]})
        elif chunk.startswith("["):
            m = re.match(r"\[([^\]]+)\]\(([^)]+)\)", chunk)
            out.append({"type": "text", "text": m.group(1),
                        "marks": [{"type": "link", "attrs": {"href": m.group(2)}}]})
        else:
            out.append({"type": "text", "text": chunk})
    return out or [{"type": "text", "text": text}]


def md_to_tiptap(md_text: str) -> str:
    """Markdown -> Skool's '[v2]<json-array-of-nodes>' format."""
    nodes = []
    lines = md_text.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        # code fence
        if line.strip().startswith("```"):
            buf = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                buf.append(lines[i]); i += 1
            nodes.append({"type": "codeBlock",
                          "content": [{"type": "text", "text": "\n".join(buf)}]})
            i += 1
            continue
        if line.strip() == "---":
            nodes.append({"type": "horizontalRule"})
            i += 1
            continue
        if line.strip().startswith(">"):
            txt = re.sub(r"^\s*>\s?", "", line)
            nodes.append({"type": "blockquote",
                          "content": [{"type": "paragraph",
                                       "content": inline_to_tiptap(txt)}]})
            i += 1
            continue
        h = re.match(r"^(#{1,3})\s+(.*)", line)
        if h:
            nodes.append({"type": "heading", "attrs": {"level": len(h.group(1))},
                          "content": inline_to_tiptap(h.group(2))})
            i += 1
            continue
        if re.match(r"^\s*([-*]|\d+\.)\s+", line):
            items = []
            while i < len(lines) and re.match(r"^\s*([-*]|\d+\.)\s+", lines[i]):
                txt = re.sub(r"^\s*([-*]|\d+\.)\s+", "", lines[i])
                items.append({"type": "listItem",
                              "content": [{"type": "paragraph",
                                           "content": inline_to_tiptap(txt)}]})
                i += 1
            nodes.append({"type": "bulletList", "content": items})
            continue
        if line.strip() == "":
            nodes.append({"type": "paragraph",
                          "content": [{"type": "hardBreak"}]})
            i += 1
            continue
        nodes.append({"type": "paragraph", "content": inline_to_tiptap(line)})
        i += 1
    return "[v2]" + json.dumps(nodes, separators=(",", ":"))

# --------------------------- helpers -----------------------------------------

def show_request(method: str, path: str, body: dict | None) -> None:
    print("=" * 60)
    print(f"  {method} {API}{path}")
    if body is not None:
        print("  Body:")
        print(json.dumps(body, indent=2)[:4000])
    print("=" * 60)


def slug_to_group_id(slug: str, token: str) -> str:
    """Resolve a community slug (the one in the Skool URL) to its group_id."""
    data = get_json(f"/groups/{slug}", token)
    gid = data.get("id") or data.get("group_id")
    if not gid:
        sys.exit(f"Could not resolve group_id for community '{slug}'. "
                 f"Response: {json.dumps(data)[:300]}")
    return gid

# --------------------------- commands ----------------------------------------

def cmd_list_courses(args, token):
    gid = args.group_id or slug_to_group_id(args.community, token)
    data = get_json(f"/groups/{gid}/courses", token)
    rows = data.get("courses", data) if isinstance(data, dict) else data
    for c in rows:
        m = c.get("metadata", {})
        print(f"{c['id']}  | {m.get('title','(untitled)'):<40}  "
              f"modules={m.get('num_modules','?'):<3}  slug={c.get('name','')}")


def cmd_list_lessons(args, token):
    data = get_json(f"/courses/{args.course_id}?withChildren=true", token)
    seen: set[str] = set()
    def walk(node, depth=0):
        if isinstance(node, dict):
            if "course" in node and isinstance(node["course"], dict):
                c = node["course"]
                cid = c.get("id", "")
                if cid and cid not in seen:
                    seen.add(cid)
                    m = c.get("metadata", {})
                    title = m.get("title", "(untitled)")
                    ut = c.get("unit_type", "?")
                    print(f"{'  '*depth}- [{ut}] {title}  (id={cid})")
                for child in node.get("children", []) or []:
                    walk(child, depth + 1)
        elif isinstance(node, list):
            for v in node:
                walk(v, depth)
    walk(data)


def cmd_create_course(args, token):
    gid = args.group_id or slug_to_group_id(args.community, token)
    desc = md_to_tiptap(open(args.md).read()) if args.md else "[v2][]"
    body = {
        "group_id": gid,
        "unit_type": "course",
        "state": 2,
        "metadata": {"title": args.title, "desc": desc, "privacy": 0},
    }
    show_request("POST", "/courses", body)
    if not args.confirm:
        print("\nDRY RUN — nothing sent. Add --confirm to create.")
        return
    status, resp = req("POST", "/courses", token, body)
    print(f"\nHTTP {status}")
    if status == 200:
        new = json.loads(resp)
        print(f"Course created: id={new['id']} slug={new.get('name','')}")
        print(f"View: {WEB}/{args.community or '<slug>'}/classroom/{new.get('name','')}")
    else:
        print(resp[:800])


def cmd_create_lesson(args, token):
    gid = args.group_id or slug_to_group_id(args.community, token)
    desc = md_to_tiptap(open(args.md).read()) if args.md else "[v2][]"
    body = {
        "group_id": gid,
        "parent_id": args.course_id,
        "root_id": args.course_id,
        "unit_type": "module",
        "state": 2,
        "metadata": {"title": args.title, "desc": desc},
    }
    if args.video:
        body["metadata"]["video_link"] = args.video
    show_request("POST", "/courses", body)
    if not args.confirm:
        print("\nDRY RUN — nothing sent. Add --confirm to create.")
        return
    status, resp = req("POST", "/courses", token, body)
    print(f"\nHTTP {status}")
    if status == 200:
        new = json.loads(resp)
        print(f"Lesson created: id={new['id']} slug={new.get('name','')}")
    else:
        print(resp[:800])


def cmd_update_lesson(args, token):
    cur = get_json(f"/courses/{args.lesson_id}?withChildren=true", token)
    course = cur.get("course", cur)
    cur_title = course.get("metadata", {}).get("title", "")
    if cur_title != args.expect_title:
        sys.exit(f"SAFETY STOP: lesson {args.lesson_id} is titled '{cur_title}', "
                 f"not '{args.expect_title}'. Refusing to edit.")
    desc = md_to_tiptap(open(args.md).read()) if args.md else \
        course["metadata"].get("desc", "[v2][]")
    new_meta = dict(course.get("metadata", {}))
    new_meta["desc"] = desc
    body = {"metadata": new_meta}
    show_request("PUT", f"/courses/{args.lesson_id}", body)
    if not args.confirm:
        print(f"\nDRY RUN — current title confirmed: '{cur_title}'. "
              f"Add --confirm to update.")
        return
    status, resp = req("PUT", f"/courses/{args.lesson_id}", token, body)
    print(f"\nHTTP {status}\n{resp[:400]}")


def cmd_md_preview(args, token):
    """Show the TipTap JSON a markdown file converts to. No network call."""
    print(md_to_tiptap(open(args.md).read()))

# --------------------------- entry -------------------------------------------

def main():
    p = argparse.ArgumentParser(
        prog="skool",
        description="Build your Skool community classroom from the CLI.",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    lc = sub.add_parser("list-courses", help="List courses in a community")
    g = lc.add_mutually_exclusive_group(required=True)
    g.add_argument("--community", help="Community slug (URL part)")
    g.add_argument("--group-id", help="Community group id (skip slug lookup)")
    lc.set_defaults(func=cmd_list_courses)

    ll = sub.add_parser("list-lessons", help="List lessons in a course")
    ll.add_argument("--course-id", required=True)
    ll.set_defaults(func=cmd_list_lessons)

    cc = sub.add_parser("create-course", help="Create a new course")
    cg = cc.add_mutually_exclusive_group(required=True)
    cg.add_argument("--community")
    cg.add_argument("--group-id")
    cc.add_argument("--title", required=True)
    cc.add_argument("--md", help="Markdown file for course description")
    cc.add_argument("--confirm", action="store_true")
    cc.set_defaults(func=cmd_create_course)

    cl = sub.add_parser("create-lesson", help="Create a new lesson under a course")
    clg = cl.add_mutually_exclusive_group(required=True)
    clg.add_argument("--community")
    clg.add_argument("--group-id")
    cl.add_argument("--course-id", required=True, help="Parent course id")
    cl.add_argument("--title", required=True)
    cl.add_argument("--md", help="Markdown file for the lesson body")
    cl.add_argument("--video", help="Optional video URL")
    cl.add_argument("--confirm", action="store_true")
    cl.set_defaults(func=cmd_create_lesson)

    ul = sub.add_parser("update-lesson",
                        help="Update a lesson body (guarded by --expect-title)")
    ul.add_argument("--lesson-id", required=True)
    ul.add_argument("--expect-title", required=True)
    ul.add_argument("--md", required=True)
    ul.add_argument("--confirm", action="store_true")
    ul.set_defaults(func=cmd_update_lesson)

    pv = sub.add_parser("md-preview",
                        help="Show TipTap JSON a markdown file converts to")
    pv.add_argument("--md", required=True)
    pv.set_defaults(func=cmd_md_preview)

    args = p.parse_args()
    token = load_token()
    args.func(args, token)


if __name__ == "__main__":
    main()
