#!/usr/bin/env python3
"""
Auto-debug script (demo).
- Parses test output
- Optionally calls LLM (if not using --mock)
- Applies patch and runs tests
- Optionally pushes and creates PR (if not --dry-run)
"""

import argparse, os, re, subprocess, json
from pathlib import Path
import tempfile, sys

def run(cmd, cwd=None, capture=True):
    if capture:
        return subprocess.check_output(cmd, shell=True, cwd=cwd, text=True, stderr=subprocess.STDOUT)
    else:
        return subprocess.call(cmd, shell=True, cwd=cwd)

def extract_failures(test_output):
    # Return the whole output or concise failing parts
    out = test_output
    # try to capture jest failure block
    m = re.search(r"FAIL[\\s\\S]*", out)
    if m:
        return m.group(0)
    return out

def gather_files_for_context(fail_text, max_files=8):
    # For demo: return the add.js file snippet
    snippets = []
    files = ['src/add.js']
    for f in files:
        try:
            content = Path(f).read_text()
            snippets.append(f"===== {f} =====\n{content}")
        except Exception:
            snippets.append(f"===== {f} =====\n<could not read>")
    return "\n\n".join(snippets)

def simulate_llm_response(failure, files_context):
    # For this sample, return a JSON string with a patch that fixes add.js
    patch = """*** Begin Patch
*** Update File: src/add.js
@@
 function add(a, b) {
-  // BUG: incorrect operation (was subtract)
-  return a - b;
+  // FIX: correct operation should be addition
+  return a + b;
 }
*** End Patch
"""
    response = {
        "root_cause": "add() used subtraction instead of addition, causing tests expecting sum to fail.",
        "patch": patch,
        "explanation": "The add function returns a - b when it should return a + b.",
        "suggested_tests": "Add edge tests for zero and negative numbers.",
        "confidence": 95
    }
    return json.dumps(response)

def apply_patch_from_unified(patch_text):
    # This demo patch format is simple. We'll write a minimal unified diff and apply using git apply.
    # Convert the demo "Begin Patch" format into a proper unified diff or directly overwrite file.
    # For simplicity, parse the patch to extract replacement lines.
    # If the patch includes 'Update File: src/add.js', detect and replace the function body.
    if "Update File: src/add.js" in patch_text:
        # Simple replace: find function and rewrite
        p = Path("src/add.js")
        content = p.read_text()
        new_content = re.sub(r"function add\\([\\s\\S]*?\\n\\}", "function add(a, b) {\\n  // FIX: correct operation should be addition\\n  return a + b;\\n}\\n", content)
        if new_content == content:
            # fallback: write exact expected content
            new_content = "function add(a, b) {\\n  // FIX: correct operation should be addition\\n  return a + b;\\n}\\n\\nmodule.exports = add;\\n"
        p.write_text(new_content)
        return True
    return False

def create_branch_and_commit(branch_name):
    run("git config user.email 'autobot@example.com'", capture=False)
    run("git config user.name 'Auto Debugger'", capture=False)
    run(f"git checkout -b {branch_name}", capture=False)
    run("git add -A", capture=False)
    run("git commit -m 'Auto-debug: apply suggested patch' || true", capture=False)

def push_and_create_pr(branch_name, title, body):
    # For demo we skip actual push/PR unless env vars are provided
    token = os.environ.get("GITHUB_TOKEN")
    repo = os.environ.get("GH_REPOSITORY") or os.environ.get("GITHUB_REPOSITORY")
    if not token or not repo:
        print("No GITHUB_TOKEN or GITHUB_REPOSITORY set — skipping push/PR creation.")
        return None
    # push
    run(f"git push origin {branch_name}", capture=False)
    # Creating PR via API is omitted in demo to avoid extra dependencies
    return f"https://github.com/{repo}/pull/new/{branch_name}"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--test-output-file", required=True)
    ap.add_argument("--branch", default="auto-debug/mock")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--mock", action="store_true", help="Use mock LLM response (no network required)")
    args = ap.parse_args()

    txt = Path(args.test_output_file).read_text()
    failures = extract_failures(txt)
    files_ctx = gather_files_for_context(failures)

    if args.mock:
        llm_json = simulate_llm_response(failures, files_ctx)
    else:
        # Real LLM call (very simplified). You need OPENAI_API_KEY set.
        try:
            import openai
            openai.api_key = os.environ.get("OPENAI_API_KEY")
            prompt = f"FAILURE:\\n{failures}\\n\\nFILES:\\n{files_ctx}\\n\\nReturn JSON with keys root_cause, patch, explanation, suggested_tests, confidence."
            resp = openai.ChatCompletion.create(
                model="gpt-4o-mini",
                messages=[{"role":"user","content":prompt}],
                temperature=0.0,
                max_tokens=1500
            )
            llm_json = resp['choices'][0]['message']['content']
        except Exception as e:
            print("LLM call failed:", e)
            sys.exit(1)

    try:
        parsed = json.loads(llm_json)
    except Exception:
        # Try to extract JSON block
        m = re.search(r"\\{[\\s\\S]*\\}", llm_json)
        if not m:
            print("Could not parse LLM response as JSON. Response:")
            print(llm_json)
            sys.exit(1)
        parsed = json.loads(m.group(0))

    print("LLM root cause:", parsed.get("root_cause"))
    patch = parsed.get("patch", "")
    if not patch:
        print("No patch suggested by LLM.")
        sys.exit(0)

    print("Applying patch...")
    ok = apply_patch_from_unified(patch)
    if not ok:
        print("Failed to apply patch.")
        sys.exit(1)

    # Commit the change to a branch
    create_branch_and_commit(args.branch)

    # Run tests
    try:
        print("Running tests after applying patch...")
        out = run("npm test 2>&1 | tee /tmp/test_after.txt", capture=True)
        # Note: capture=True returns output; also saved to /tmp/test_after.txt
        if "FAIL" in out or "failing" in out.lower():
            print("Tests still failing after patch. Output:")
            print(out)
            sys.exit(2)
        else:
            print("Tests passed after applying patch!")
            pr_url = None
            if not args.dry_run:
                pr_url = push_and_create_pr(args.branch, "Auto-debug: suggested fix", parsed.get("explanation",""))
            print("Done. PR URL (if created):", pr_url)
    except subprocess.CalledProcessError as e:
        print("Running tests failed:", e.output)
        sys.exit(2)

if __name__ == "__main__":
    main()
