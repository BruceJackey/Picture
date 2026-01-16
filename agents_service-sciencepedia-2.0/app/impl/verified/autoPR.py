#!/usr/bin/env python3
# ---------------------------------------------------------------------------
# autoPR.py — auto get the repo with PR that are open and require your review
#             then get git diff files by change category and open the output file
#
# Usage:
#   python autoPR.py [base_branch] [target_branch] [--skip SKIP ...] [--list]

#   base_branch          - first ref / branch / commit (default: origin/main)
#   target_branch        - second ref (default: origin/data)
#   --skip, -s           - skip repositories by name or index (e.g. --skip repo1 2 3)
#   --list, -l           - list repos and interactively select which to process

# Examples:
#   python autoPR.py 
#   python autoPR.py origin/main origin/data
#   python autoPR.py --list
#   python autoPR.py --skip field_theory 2 3
# ---------------------------------------------------------------------------
import os
import re
import sys
import json
import time
import secrets
import argparse
import shutil
import subprocess
from pathlib import Path
from collections import defaultdict

def run_git_command(command, git_dir='.'):
    """Runs a git command in a specific directory and returns the output."""
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=True,
            cwd=git_dir
        )
        return result.stdout.strip()
    except subprocess.CalledProcessError as e:
        print(f"Error running git command: {' '.join(command)} in '{git_dir}'", file=sys.stderr)
        print(f"Stderr: {e.stderr}", file=sys.stderr)
        sys.exit(1)
    except FileNotFoundError:
        print(f"Error: The directory '{git_dir}' does not exist.", file=sys.stderr)
        sys.exit(1)


def get_current_branch(git_dir='.'):
    """Gets current branch in git directory, or 'HEAD' if in detached HEAD state."""
    # Use 'git rev-parse --abbrev-ref HEAD' for a robust way to get the branch name.
    return run_git_command(['git', 'rev-parse', '--abbrev-ref', 'HEAD'], git_dir=git_dir)


def group_diff_by_status(git_dir, base_branch, target_branch, exclude_patterns=None):
    """
    Runs git diff in the specified directory and groups changed files by status.
    Returns a tuple of (grouped_files, status_counts).
    """
    if exclude_patterns is None:
        exclude_patterns = []

    # Build the pathspec arguments for exclusion with recursive patterns.
    pathspec = [f":(exclude){pat}" for pat in exclude_patterns]

    # -c core.quotePath=false for unicode output 
    # --diff-filter=ACDMRTUXB ensures we get a single status letter.
    # The -- pathspec separator is crucial.
    command = [
        'git', '-c', 'core.quotePath=false', 'diff', '--name-status',
        '--diff-filter=ACDMRTUXB', f"{base_branch}..{target_branch}", '--'
    ] + pathspec

    diff_output = run_git_command(command, git_dir=git_dir)

    # Use a dictionary to group files by their status.
    grouped_files = defaultdict(list)
    status_counts = defaultdict(int)

    # Process each line of the diff output.
    for line in diff_output.splitlines():
        if not line:
            continue

        parts = line.split(maxsplit=1)
        status = parts[0]
        filename = parts[1]

        # 'status' can be 'A', 'M', 'D', 'R100', 'C90', etc, only first letter needed
        status_letter = status[0]

        # For renamed/copied files, add the original and new filenames.
        if status_letter in ['R', 'C']:
            # Renames/copies have two filenames separated by a tab.
            old_name, new_name = filename.split('\t', 1)
            grouped_files[status_letter].append(f"{old_name} -> {new_name}")
        else:
            grouped_files[status_letter].append(filename)

        status_counts[status_letter] += 1

    return grouped_files, status_counts


def get_anchor(header):
    # Sanitize the header text to create a link anchor, lowercase - connector convention 
    anchor = re.sub(r'[^a-zA-Z0-9\s-]', '', header).strip().replace(' ', '-').lower()
    return anchor


def generate_markdown_toc(headers):
    """Generates a Markdown table of contents from a list of header strings."""
    toc_lines = []
    for header in headers:
        # Prepend a '#' to the anchor to create a link.
        anchor = f"#{get_anchor(header)}"
        toc_lines.append(f"- [{header}]({anchor})")
    return "\n".join(toc_lines)


def git_diff_repo(repo, base_branch="origin/main", target_branch="origin/data"):
    """get filename-level diff info and write to a markdown file for readbility"""

    git_dir = Path.cwd() / f"{repo}"
    # Verify that the directory is a git repository.
    if not os.path.isdir(os.path.join(git_dir, '.git')):
        print(f"Error: '{git_dir}' is not a valid git repository.", file=sys.stderr)
        sys.exit(1)

    # Define files to exclude.
    excludes = []
    excludes = ['**/log.json']
    excludes = ['**/log.json', '**/question_list.json', '**/metadata.json']

    # Get the grouped files and status counts from the correct directory.
    grouped_files, status_counts = group_diff_by_status(git_dir, base_branch, target_branch, excludes)

    # redirect the git diff output to an output markdown filename for readbility
    git_diff_file = f"/tmp/{repo}.md"

    # Define headers to be used in the document and the TOC
    headers = {
        'A': 'Added Files',
        'M': 'Modified Files',
        'D': 'Deleted Files',
        'R': 'Renamed Files',
        'C': 'Copied Files',
        'U': 'Unmerged/Conflict Files',
        '?': 'Other Changes'  # Fallback for unknown statuses
    }

    # Define the print order for the categories.
    print_order = ['M', 'D', 'R', 'C', 'U', '?', 'A']

    with open(git_diff_file, 'w') as f:
        # --- Main header ---
        f.write(f"# Git Diff Summary\n\n")
        f.write(f"**Repository:** `{os.path.abspath(git_dir)}`\n")
        f.write(f"**Comparison:** `{base_branch}`...`{target_branch}`\n\n")

        # --- Table of Contents ---
        toc_headers = []
        # Only add TOC if there are changes
        if any(status_counts.values()):
            toc_headers.append("File Change Statistics")
            for status_letter in print_order:
                if grouped_files[status_letter]:
                    toc_headers.append(headers.get(status_letter, headers['?']))

        if toc_headers:
            f.write("## Table of Contents\n\n")
            f.write(generate_markdown_toc(toc_headers))
            f.write("\n\n---\n\n")

        # --- Summary Statistics ---
        status_names = {
            'A': 'Added', 'M': 'Modified', 'D': 'Deleted',
            'R': 'Renamed', 'C': 'Copied', 'U': 'Unmerged',
            'T': 'Type Changed', 'X': 'Unknown', 'B': 'Broken'
        }
        if not status_counts:
            f.write("No changes found.\n")
        else:
            f.write("## File Change Statistics\n\n")
            for status_letter in sorted(status_counts.keys()):
                count = status_counts[status_letter]
                name = status_names.get(status_letter, status_letter)
                f.write(f"- **{name}:** {count} file{'s' if count != 1 else ''}\n")

        # --- Write the grouped file lists section with Markdown formatting ---
        f.write("\n---\n\n")
        f.write("# Detailed File Changes\n\n")

        # Iterate through the defined print order to display the groups.
        for status in print_order:
            if grouped_files[status]:
                header_text = headers.get(status, headers['?'])
                anchor = get_anchor(header_text)
                f.write(f'### <a id="{anchor}"></a> {header_text}\n\n')
                for filename in grouped_files[status]:
                    f.write(f"- `{filename}`\n")
                f.write("\n")

    print(f"Pull check results [{base_branch}] --> [{target_branch}] written to: {git_diff_file}")
    # os.system(f'open "{git_diff_file}"')
    return git_diff_file


def git_diff_repoList(repoList, base_branch="origin/main", target_branch="origin/data"):
    git_diff_fileList = []
    for repo in repoList:
        # check whether a previous local git repo exists 
        repo_path = Path.cwd() / f"{repo}"
        if Path(repo_path).exists():
            shutil.rmtree(repo_path)

        # download minimal git info of the repo repository
        clone_url = f"git@github.com:SiliconEinstein/{repo}.git"
        subprocess.run(
            ["git", "clone", "--filter=blob:none", "--no-checkout", clone_url, str(repo_path)],
            check=True
        )

        # Perform diff
        git_diff_file = git_diff_repo(repo, base_branch, target_branch)
        git_diff_fileList.append(git_diff_file)
    return git_diff_fileList


def get_PR_repoList(skip_repos=None):
    """get the repo list with PR that are open and require your review."""
    if skip_repos is None:
        skip_repos = set()
    # 1 – Run the CLI and capture JSON
    cmd = [
        "gh", "search", "prs",
        "--review-requested=@me",
        "--state=open",
        "--json", "repository,createdAt"
    ]
    raw = subprocess.check_output(cmd, text=True)
    prs = json.loads(raw)               # list of PR objects

    # 2 – Pull out the repo names and deduplicate
    # Group PRs by repository and find the oldest PR per repo
    repo_oldest_pr = {}
    for pr in prs:
        repo_name = pr["repository"]["name"]
        created_at = pr["createdAt"]
        
        if repo_name not in repo_oldest_pr or created_at < repo_oldest_pr[repo_name]:
            repo_oldest_pr[repo_name] = created_at
    
    # Sort repositories by oldest PR creation time (oldest first)
    all_repos = sorted(repo_oldest_pr.keys(), key=lambda repo: repo_oldest_pr[repo])
    
    # 4 - Process skip arguments (both names and indices)
    skip_repos_resolved = set()
    for skip_item in skip_repos:
        if skip_item.isdigit():
            # Handle index (1-based)
            idx = int(skip_item) - 1
            if 0 <= idx < len(all_repos):
                skip_repos_resolved.add(all_repos[idx])
            else:
                print(f"Warning: Index {skip_item} is out of range (1-{len(all_repos)})")
        else:
            # Handle repository name
            skip_repos_resolved.add(skip_item)
    
    # 5 - Filter out skipped repositories
    repoList = [repo for repo in all_repos if repo not in skip_repos_resolved]
    skipped_repos = [repo for repo in all_repos if repo in skip_repos_resolved]
    
    print(f"\n🔍 Found {len(all_repos)} repositories that need review:")
    print("=" * 50)
    for i, repo in enumerate(all_repos, 1):
        print(f"{i:2d}. {repo}")
    print("=" * 50)
    
    if skipped_repos:
        print(f"")
        print(f"⏭️  Skipped repositories:")
        print("-" * 50)
        for repo in skipped_repos:
            # Find the index of this repo in all_repos
            repo_index = all_repos.index(repo) + 1
            print(f"{repo_index:2d}. {repo}")
        print("-" * 50)
    
    print()
    # print(repoList); sys.exit()
    return repoList


def list_and_select_repos(skip_repos=None):
    """List repos that need review and prompt user to select by index."""
    repoList = get_PR_repoList(skip_repos)
    
    if not repoList:
        print("No repositories found that require your review.")
        return []
    
    while True:
        try:
            user_input = input("Enter the index(es) to process (e.g., '1', '1 3 5', '1,3,5', '1-3', or 'all'): ").strip()
            
            if user_input.lower() == 'all':
                return repoList
            
            if user_input == '':
                print("Please enter a valid selection.")
                continue
                
            # Handle both comma and space separated values
            if ',' in user_input:
                parts = user_input.split(',')
            else:
                parts = user_input.split()
            
            indices = []
            for part in parts:
                part = part.strip()
                if '-' in part:
                    start, end = map(int, part.split('-'))
                    indices.extend(range(start, end + 1))
                else:
                    indices.append(int(part))
            
            selected_repos = []
            for idx in indices:
                if 1 <= idx <= len(repoList):
                    selected_repos.append(repoList[idx - 1])
                else:
                    print(f"Warning: Index {idx} is out of range (1-{len(repoList)})")
            
            if not selected_repos:
                print("No valid repositories selected. Please try again.")
                continue
                
            print(f"\nSelected repositories:")
            for repo in selected_repos:
                print(f"- {repo}")
            print()
            
            return selected_repos
            
        except ValueError:
            print("Invalid input. Please enter numbers separated by spaces or commas (e.g., '1 3 5', '1,3,5', '1-3') or 'all'.")
        except KeyboardInterrupt:
            print("\nOperation cancelled.")
            sys.exit(0)
        except EOFError:
            print("\nOperation cancelled.")
            sys.exit(0)

if __name__ == '__main__':
    # --- Argument Parsing with argparse ---
    parser = argparse.ArgumentParser(
        description='Group git diff filenames by change category and open the output file.',
        formatter_class=argparse.RawTextHelpFormatter,
        epilog='Examples:\n'
                 '  # Compare origin/main to feature-branch in a specific directory\n'
                 '  python autoPR.py origin/main feature-branch\n\n'
                 '  # Skip certain repositories by name or index\n'
                 '  python autoPR.py --skip repo1 2 3\n\n'
    )
    parser.add_argument(
        'base_branch',
        nargs='?',
        default='origin/main',
        help='The base ref, branch, or commit (default: origin/main)'
    )
    parser.add_argument(
        'target_branch',
        nargs='?',
        default='origin/data',
        help='The target ref, branch, or commit (default: origin/data)'
    )
    # Create mutually exclusive group for skip and list
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        '--skip', '-s',
        nargs='*',
        default=[],
        help='List of repository names or indices to skip (e.g., --skip repo1 2 3)'
    )
    mode_group.add_argument(
        '--list', '-l',
        action='store_true',
        help='List repos that need review and ask for selection by index'
    )
    args = parser.parse_args()
    base_branch = args.base_branch
    target_branch = args.target_branch
    skip_repos = set(args.skip)

    if args.list:
        repoList = list_and_select_repos()
    else:
        repoList = get_PR_repoList(skip_repos)
    
    if not repoList:
        print("No repositories to process.")
        sys.exit(0)
        
    git_diff_fileList = git_diff_repoList(repoList, base_branch, target_branch)
    cmd = [
        "vim", "-p", *git_diff_fileList
    ]
    subprocess.run(cmd, text=True)
