#!/usr/bin/env python
# -*- coding: utf-8 -*-
import re
import sys
import argparse
import unicodedata
from pathlib import Path
from create_py_topics import get_md_topics_lines

UNICODE_PATTERN = None  # placeholder

def get_sanitized_field_directory_name(text: str) -> str:
    """
    Cleans and sanitizes a string to make it a valid, cross-platform folder name.
    
    This function performs the following steps:
    1. Removes content in parentheses.
    2. Removes possessive 's and ’s.
    3. Normalizes all whitespace to single spaces.
    4. Replaces spaces and slashes with underscores.
    5. Removes a list of special characters forbidden in many filesystems.
    6. Normalizes the Unicode representation to NFC for cross-platform compatibility.
    """
    # 1. Strip content in parentheses and leading/trailing dashes/spaces
    sanitized = re.sub(r'\([^)]*\)', '', text).strip(" -")
    # 2. Remove possessives
    sanitized = sanitized.replace("'s", "").replace("’s", "")
    # 3. Normalize whitespace to single spaces
    sanitized = ' '.join(sanitized.strip().split())
    # 4. Replace spaces and slashes with underscores for a single-token name
    sanitized = sanitized.replace(" ", "_").replace("/", "_").replace("÷", "_")
    # 5. Remove a list of special characters
    to_remove = "'’*,.:×^%!&$#\\()[]{}\"<>|?"
    sanitized = sanitized.translate(str.maketrans("", "", to_remove))
    # 6. Normalize Unicode for cross-platform consistency (very good practice)
    sanitized = unicodedata.normalize("NFC", sanitized)
    return sanitized


def get_unicode_pattern():
    # special unicode allowed in the directory name 
    unicodes = ['\u00E4', '\u00E8', '\u00E9', '\u00EA', '\u00EB', '\u00F6',  # ä, è, é, ê, ë, ö
                '\u00F2', '\u00F3', '\u00F4', '\u00F9', '\u00FA', '\u00FC',  # ò, ó, ô, ù, ú, ü
                '\u00E0', '\u00EE', '\u0161', '\u0142', '\u00F8', '\u00E1',  # à, î, š, ł, ø, á
                '\u0391', '\u0392', '\u0393', '\u0394', '\u0395', '\u0396',  # Α, Β, Γ, Δ, Ε, Ζ
                '\u0397', '\u0398', '\u0399', '\u039A', '\u039B', '\u039C',  # Η, Θ, Ι, Κ, Λ, Μ
                '\u039D', '\u039E', '\u039F', '\u03A0', '\u03A1', '\u03A3',  # Ν, Ξ, Ο, Π, Ρ, Σ
                '\u03A4', '\u03A5', '\u03A6', '\u03A7', '\u03A8', '\u03A9',  # Τ, Υ, Φ, Χ, Ψ, Ω
                '\u03B1', '\u03B2', '\u03B3', '\u03B4', '\u03B5', '\u03B6',  # α, β, γ, δ, ε, ζ
                '\u03B7', '\u03B8', '\u03B9', '\u03BA', '\u03BB', '\u03BC',  # η, θ, ι, κ, λ, μ
                '\u03BD', '\u03BE', '\u03BF', '\u03C0', '\u03C1', '\u03C2',  # ν, ξ, ο, π, ρ, ς
                '\u03C3', '\u03C4', '\u03C5', '\u03C6', '\u03C7', '\u03C8',  # σ, τ, υ, φ, χ, ψ
                '\u03C9'                                                     # ω
                ]
    normalized_chars = [unicodedata.normalize("NFC", ch) for ch in unicodes]
    # re.escape(ch) handles special characters safely (like [], ^, etc.).
    escaped = ''.join(re.escape(ch) for ch in normalized_chars)
    unicode_pattern = f"[{escaped}]"
    return unicode_pattern


if UNICODE_PATTERN is None:
    UNICODE_PATTERN = get_unicode_pattern()


def check_names_in_raw_dir(raw_dir):
    """Check for problematic directory names in a raw directory."""
    for problem_dir in Path(raw_dir).iterdir():
        if problem_dir.is_dir():
            directory_name = problem_dir.name
            check_directory_name(directory_name)


def check_directory_name(directory_name):
    """make sure the """
    # the - must be put at the very end all escaped using \-
    cleaned = re.sub(r'[a-zA-Z0-9_→←⇒⇔+-]', '', directory_name)
    # cleaned = re.sub(r'[a-zA-Z0-9_→←⇒⇔≃=+-]', '', directory_name)

    # Remove all matching unicode characters
    cleaned = re.sub(UNICODE_PATTERN, '', cleaned)
    if cleaned != '':
        print("-"*60)
        print(f"{cleaned:<10}     {directory_name}")
        print("-"*60)
        print(f"ERROR: Invalid characters '{cleaned}' found in directory name: {directory_name}")
        print("Only alphanumeric characters, underscores, hyphens, and specific Unicode characters are allowed.")
        sys.exit(f"Directory name validation failed for: {directory_name}")


def check_md_list(mdfile):
    topics, _ = get_md_topics_lines(mdfile)
    for topic in topics:
        directory_name = get_sanitized_field_directory_name(topic)
        print(directory_name)
        check_directory_name(directory_name)


if __name__ == '__main__':
    parser = argparse.ArgumentParser( description="check field directory setup in a raw directories")
    parser.add_argument('-f', "--mdfile",  default=None, help="path to makedown file containing field toipcs")
    parser.add_argument('-d', "--raw_dir", default=None, help="path to raw dir containing field directories")
    args = parser.parse_args()

    mdfile  = args.mdfile
    raw_dir = args.raw_dir
    if mdfile and (raw_dir is None):
        # check topics in markdown file 
        check_md_list(mdfile)
    elif raw_dir and (mdfile is None):
        # check field directory names under raw directory
        check_names_in_raw_dir(raw_dir)
    else:
        parser.print_help()
