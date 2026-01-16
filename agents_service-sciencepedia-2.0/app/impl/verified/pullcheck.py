#!/usr/bin/env python3
# ---------------------------------------------------------------------------
# pullcheck.py — Group git diff filenames by change category and open the output file
#
# Usage:
#   python pullcheck.py [-d GIT_DIR] [BASE] [TARGET]
#
#   -d, --dir GIT_DIR – path to the git repository (default: current directory)
#   BASE              – first ref / branch / commit (default: origin/main)
#   TARGET            – second ref (default: currently checked-out branch)
#
# Example:
#   python pullcheck.py -d /path/to/my/repo origin/main feature-branch
#   python pullcheck.py origin/main feature-branch  (if run from within the repo)
# ---------------------------------------------------------------------------
import os
import sys
import re
import time
import secrets
import argparse
import subprocess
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


def group_diff_by_status(git_dir, base_ref, target_ref, exclude_patterns=None):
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
        '--diff-filter=ACDMRTUXB', f"{base_ref}..{target_ref}", '--'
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


def main():
    """Main function to run the script."""
    # --- Argument Parsing with argparse ---
    parser = argparse.ArgumentParser(
        description='Group git diff filenames by change category and open the output file.',
        formatter_class=argparse.RawTextHelpFormatter,
        epilog='Examples:\n'
                 '  # Compare main to feature-branch in a specific directory\n'
                 '  python pullcheck.py -d /path/to/my/repo origin/main feature-branch\n\n'
                 '  # Compare main to the current branch in the current directory\n'
                 '  python pullcheck.py origin/main'
    )
    parser.add_argument(
        '-d', '--dir',
        default='.',
        dest='git_dir',
        help='Path to the git repository (default: current directory)'
    )
    parser.add_argument(
        'base',
        nargs='?',
        default='origin/main',
        help='The base ref, branch, or commit (default: origin/main)'
    )
    parser.add_argument(
        'target',
        nargs='?',
        default=None,
        help='The target ref, branch, or commit (default: current branch)'
    )
    args = parser.parse_args()

    # Assign parsed arguments to variables
    git_dir = args.git_dir
    base_ref = args.base
    # If the target is not specified, get the current branch from the git_dir
    target_ref = args.target if args.target is not None else get_current_branch(git_dir=git_dir)


    # Verify that the directory is a git repository.
    if not os.path.isdir(os.path.join(git_dir, '.git')):
        print(f"Error: '{git_dir}' is not a valid git repository.", file=sys.stderr)
        sys.exit(1)

    # Define files to exclude.
    excludes = ['**/log.json']

    # Get the grouped files and status counts from the correct directory.
    grouped_files, status_counts = group_diff_by_status(git_dir, base_ref, target_ref, excludes)

    # redirect the git diff output to an output markdown filename for readbility
    ts = time.strftime("%H%M%S")
    rand = secrets.token_hex(4)
    output_filename = f"/tmp/pullcheck_{ts}-{rand}.md"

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

    with open(output_filename, 'w') as f:
        # --- Main header ---
        f.write(f"# Git Diff Summary\n\n")
        f.write(f"**Repository:** `{os.path.abspath(git_dir)}`\n")
        f.write(f"**Comparison:** `{base_ref}`...`{target_ref}`\n\n")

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

    print(f"Pull check results [{base_ref}] --> [{target_ref}] written to: {output_filename}")
    os.system(f'open "{output_filename}"')

if __name__ == '__main__':
    main()
