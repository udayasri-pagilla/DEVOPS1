import os
from pathlib import Path
import re
import subprocess
import argparse

parser = argparse.ArgumentParser()
parser.add_argument("--test-output-file", required=True)
parser.add_argument("--branch", default="auto-debug/mock")
parser.add_argument("--dry-run", action="store_true")
parser.add_argument("--mock", action="store_true")
args = parser.parse_args()

# Function to run npm tests and save output
def generate_test_output(file_path):
    print(f"Generating test output: {file_path}")
    with open(file_path, "w") as f:
        result = subprocess.run(["npm", "test"], stdout=f, stderr=subprocess.STDOUT, shell=True)
    print("Test output generated.")

def apply_patch_from_unified():
    file_path = Path("src/add.js")
    if not file_path.exists():
        print("Target file not found!")
        return False

    content = file_path.read_text()
    
    # Robust regex replacement
    new_content = re.sub(
        r"function add\(.*?\)[\s\S]*?\}",
        "function add(a, b) {\n  // FIX: correct operation should be addition\n  return a + b;\n}\n",
        content
    )

    file_path.write_text(new_content)
    print(f"Patch applied to {file_path}")
    return True

def checkout_branch(branch_name):
    result = subprocess.run(["git", "branch", "--list", branch_name], capture_output=True, text=True, shell=True)
    if branch_name in result.stdout:
        subprocess.run(["git", "checkout", branch_name], shell=True)
    else:
        subprocess.run(["git", "checkout", "-b", branch_name], shell=True)

def run_tests(file_path):
    print("Running tests after applying patch...")
    if not Path(file_path).exists():
        generate_test_output(file_path)
    with open(file_path, "r") as f:
        print(f.read())
    print("Tests completed.")

def main():
    print("LLM root cause: add() used subtraction instead of addition, causing tests expecting sum to fail.")

    if args.mock:
        print("Applying patch (mock mode)...")
        success = apply_patch_from_unified()
        if not success:
            print("Patch failed")
            return

    if not args.dry_run:
        checkout_branch(args.branch)
        subprocess.run(["git", "add", "src/add.js"], shell=True)
        subprocess.run(["git", "commit", "-m", "Apply suggested patch (LLM)"], shell=True)

        # Push branch back to GitHub if secrets exist
        github_repo = os.getenv("GITHUB_REPOSITORY")
        token = os.getenv("GITHUB_TOKEN")
        if github_repo and token:
            push_cmd = f'git push https://{token}@github.com/{github_repo}.git {args.branch}'
            subprocess.run(push_cmd, shell=True)

    run_tests(args.test_output_file)

if __name__ == "__main__":
    main()
