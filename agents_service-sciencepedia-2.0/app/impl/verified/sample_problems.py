#!/usr/bin/env python3
"""
#===============================================================================
  Enhanced Statistics Script for Many-Body Physics Problems
  ---------------------------------------------------------
  
  This script analyzes log.json files to provide comprehensive statistics about
  verification status and generates markdown-ready output for successful problems.
  Supports both single subject directories and multi-subject analysis.
  
  Features:
  - Auto-detects single subject vs multiple subject directory structures
  - Analyzes verify_status across all log.json files using ground_truth_answer
  - Multi-subject mode: processes all subjects and creates summary table
  - Single subject mode: provides detailed statistics and problem sampling
  - Samples random successful problems with beautiful formatting
  - Difficulty filtering: filter problems by difficulty level from log.json
  - Creates structured markdown files with problems, solutions, and answers
  - Perfect table alignment for multi-subject summaries
  - Unicode symbols for enhanced terminal display
  - Flexible output path handling (absolute, relative, default placement)
  
  Directory Structure Support:
  - Single subject: parent_dir/raw/topic/number/log.json
  - Multi-subject: parent_dir/subject1/raw/topic/number/log.json
  
  Usage Examples:
  
    # Statistics only from current directory (auto-detect structure)
    python enhanced_stats.py -n 0
    
    # Sample 5 problems from single subject directory  
    python enhanced_stats.py /path/to/subject -n 5
    
    # Sample problems filtered by difficulty level
    python enhanced_stats.py /path/to/subject -n 10 -d easy
    
    # Process multiple subjects (no sampling, summary table only)
    python enhanced_stats.py /path/to/parent_with_multiple_subjects
    
    # Custom output file with relative path
    python enhanced_stats.py ./parent_dir --output my_samples.md -n 3

#===============================================================================
"""


import json
import os
import random
import argparse
from pathlib import Path
from collections import defaultdict

def detect_directory_structure(path):
    """
    Detect if the given path is a single subject directory or contains multiple subject directories.
    Returns: ('single', subject_name) or ('multiple', [subject_names])
    """
    path_obj = Path(path)
    
    # Check if this directory contains a 'raw' subdirectory
    if (path_obj / 'raw').exists():
        # Check if raw contains topic subdirectories with numbered subdirectories containing log.json
        raw_dir = path_obj / 'raw'
        topic_dirs = [d for d in raw_dir.iterdir() if d.is_dir()]
        if topic_dirs:
            # Check the first topic directory for the expected structure
            first_topic = topic_dirs[0]
            number_dirs = [d for d in first_topic.iterdir() if d.is_dir() and d.name.isdigit()]
            if number_dirs and (number_dirs[0] / 'log.json').exists():
                return 'single', path_obj.name
    
    # Check if this directory contains multiple subject directories
    subject_dirs = []
    for subdir in path_obj.iterdir():
        if subdir.is_dir() and (subdir / 'raw').exists():
            # Verify one subject has the expected structure
            raw_dir = subdir / 'raw'
            topic_dirs = [d for d in raw_dir.iterdir() if d.is_dir()]
            if topic_dirs:
                first_topic = topic_dirs[0]
                number_dirs = [d for d in first_topic.iterdir() if d.is_dir() and d.name.isdigit()]
                if number_dirs and (number_dirs[0] / 'log.json').exists():
                    subject_dirs.append(subdir.name)
    
    if subject_dirs:
        return 'multiple', sorted(subject_dirs)
    
    return 'unknown', None

def process_multiple_subjects(parent_dir, subject_names):
    """Process multiple subjects and return statistics for each"""
    results = []
    
    print("## 🔄 PROCESSING SUBJECTS")
    for i, subject in enumerate(subject_names, 1):
        print(f"📂 [{i:2d}/{len(subject_names)}] Processing subject: {subject}")
        
        subject_path = Path(parent_dir) / subject / 'raw'
        
        if subject_path.exists():
            status_counts, total_files, missing_status = analyze_verify_status(str(subject_path))
            
            success_count = status_counts.get('success', 0)
            failure_count = status_counts.get('failure', 0)
            success_rate = (success_count / total_files * 100) if total_files > 0 else 0
            
            results.append({
                'subject': subject,
                'total_files': total_files,
                'success': success_count,
                'failure': failure_count,
                'success_rate': success_rate,
                'missing_status': missing_status
            })
        else:
            print(f"⚠️  Warning: Raw directory not found for subject {subject}")
            results.append({
                'subject': subject,
                'total_files': 0,
                'success': 0,
                'failure': 0,
                'success_rate': 0,
                'missing_status': 0
            })
    
    return results

def create_subjects_markdown_table(results):
    """Create a beautiful markdown table summarizing all subjects"""
    print("\n## 📊 SUMMARY TABLE")
    print()
    
    # Calculate totals
    total_files = sum(r['total_files'] for r in results)
    total_success = sum(r['success'] for r in results)
    total_failure = sum(r['failure'] for r in results)
    total_missing = sum(r['missing_status'] for r in results)
    overall_success_rate = (total_success / total_files * 100) if total_files > 0 else 0
    
    # Prepare all data for column width calculation
    all_rows = []
    
    # Header row
    all_rows.append(["Subject", "Total Files", "✅ Success", "❎ Failure", "Success Rate", "⚠️ Missing"])
    
    # Data rows
    for result in results:
        subject_display = result['subject'].replace('_', ' ').title()
        all_rows.append([
            subject_display,
            f"{result['total_files']:,}",
            f"{result['success']:,}",
            f"{result['failure']:,}",
            f"{result['success_rate']:.1f}%",
            f"{result['missing_status']:,}"
        ])
    
    # Total row
    all_rows.append([
        "**TOTAL**",
        f"**{total_files:,}**",
        f"**{total_success:,}**",
        f"**{total_failure:,}**",
        f"**{overall_success_rate:.1f}%**",
        f"**{total_missing:,}**"
    ])
    
    # Calculate maximum width for each column
    col_widths = []
    for col in range(len(all_rows[0])):
        max_width = max(len(str(row[col])) for row in all_rows)
        col_widths.append(max_width)
    
    # Print header
    header_parts = []
    for i, header in enumerate(all_rows[0]):
        if i == 0:  # Subject column - left aligned
            header_parts.append(f" {header:<{col_widths[i]}} ")
        else:  # Other columns - right aligned
            header_parts.append(f" {header:>{col_widths[i]}} ")
    print("|" + "|".join(header_parts) + "|")
    
    # Print separator
    sep_parts = []
    for i, width in enumerate(col_widths):
        if i == 0:  # Subject column - left aligned
            sep_parts.append("-" * (width + 2))
        else:  # Other columns - right aligned  
            sep_parts.append("-" * (width + 2))
    print("|" + "|".join(sep_parts) + "|")
    
    # Print data rows
    for row in all_rows[1:]:
        row_parts = []
        for i, cell in enumerate(row):
            if i == 0:  # Subject column - left aligned
                row_parts.append(f" {cell:<{col_widths[i]}} ")
            else:  # Other columns - right aligned
                row_parts.append(f" {cell:>{col_widths[i]}} ")
        print("|" + "|".join(row_parts) + "|")
    
    return results

def analyze_verify_status(root_dir):
    """Analyze verify_status statistics across all log.json files"""
    status_counts = defaultdict(int)
    total_files = 0
    missing_status = 0
    
    root_path = Path(root_dir)
    
    for log_file in root_path.rglob("log.json"):
        total_files += 1
        try:
            with open(log_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                if 'verify_status' in data and data['verify_status']:
                    # verify_status is a list, check if it has valid verification
                    verify_list = data['verify_status']
                    if isinstance(verify_list, list) and len(verify_list) > 0:
                        # Check if ground_truth_answer exists (not null)
                        latest_verify = verify_list[-1]  # Get latest verification
                        if latest_verify.get('ground_truth_answer') is not None:
                            status_counts['success'] += 1
                        else:
                            status_counts['failure'] += 1
                    else:
                        status_counts['empty'] += 1
                else:
                    missing_status += 1
        except (json.JSONDecodeError, FileNotFoundError):
            continue
    
    return status_counts, total_files, missing_status

def find_success_log_files(root_dir, difficulty_filter=None):
    """Find all log.json files with successful verification, optionally filtered by difficulty"""
    success_files = []
    root_path = Path(root_dir)
    
    for log_file in root_path.rglob("log.json"):
        try:
            with open(log_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                if 'verify_status' in data and data['verify_status']:
                    verify_list = data['verify_status']
                    if isinstance(verify_list, list) and len(verify_list) > 0:
                        # Check if ground_truth_answer exists (not null)
                        latest_verify = verify_list[-1]
                        if latest_verify.get('ground_truth_answer') is not None:
                            # If difficulty filter is specified, check if it matches
                            if difficulty_filter is not None:
                                file_difficulty = data.get('difficulty', '').lower()
                                if file_difficulty != difficulty_filter.lower():
                                    continue
                            success_files.append(log_file)
        except (json.JSONDecodeError, FileNotFoundError, KeyError):
            continue
    
    return success_files

def load_generator_output(log_file_path):
    """Load corresponding generator_output.json file"""
    generator_file = log_file_path.parent / "generator_output.json"
    try:
        with open(generator_file, 'r', encoding='utf-8') as f:
            return json.load(f)
    except (json.JSONDecodeError, FileNotFoundError):
        return None

def load_log_data(log_file_path):
    """Load log.json file data"""
    try:
        with open(log_file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except (json.JSONDecodeError, FileNotFoundError):
        return None

def extract_problem_name(path_str):
    """Extract problem name from path"""
    path = Path(path_str)
    # Get the last two parts of the path (problem_name/number)
    if len(path.parts) >= 2:
        return f"{path.parts[-2]}/{path.parts[-1]}"
    return str(path.name)

def create_markdown_file(sampled_data, output_file):
    """Create structured Markdown file with sampled problems"""
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("# Sampled Problems\n\n")
        f.write(f"This file contains {len(sampled_data)} randomly sampled problems with verify_status: success.\n\n")
        
        # Create problem roadmap section
        f.write("## 🗺️ Problem Roadmap\n\n")
        
        # Create roadmap in problem order (not alphabetic)
        for i, data in enumerate(sampled_data, 1):
            problem_name = extract_problem_name(data['source_path'])
            parts = problem_name.split('/')
            if len(parts) == 2:
                topic_name = parts[0].replace('_', ' ')
                problem_number = parts[1]
            else:
                topic_name = problem_name.replace('_', ' ')
                problem_number = "N/A"
            
            # Convert to title case with proper handling of articles and prepositions
            def proper_title_case(text):
                words = text.split()
                result = []
                for j, word in enumerate(words):
                    if j == 0:  # First word always capitalized
                        result.append(word.capitalize())
                    elif word.lower() in ['and', 'in', 'of', 'the', 'a', 'an', 'or', 'but', 'for', 'on', 'at', 'to', 'by', 'with']:
                        result.append(word.lower())
                    else:
                        result.append(word.capitalize())
                return ' '.join(result)
            
            topic_display = proper_title_case(topic_name)
            thumbnail = data.get('thumbnail', 'No description available')
            
            # Create anchor link to problem section
            anchor = f"problem-{i}"
            f.write(f"- **[Problem {i}](#{anchor})**: **{topic_display}**\n")
            f.write(f"  - {thumbnail}\n")
        
        f.write("---\n\n")
        
        # Create detailed problem sections
        for i, data in enumerate(sampled_data, 1):
            problem_name = extract_problem_name(data['source_path'])
            # Extract topic name and number from problem_name (format: topic/number)
            parts = problem_name.split('/')
            if len(parts) == 2:
                topic_name = parts[0].replace('_', ' ')
                problem_number = parts[1]
                f.write(f"## Problem {i}\n\n")
                f.write(f"**Topic**: {topic_name} ({problem_number})\n\n")
            else:
                # Fallback if format is unexpected
                f.write(f"## Problem {i}\n\n")
                f.write(f"**Topic**: {problem_name.replace('_', ' ')}\n\n")
            
            # Add thumbnail if available
            if data.get('thumbnail'):
                f.write(f"**Thumbnail**: {data['thumbnail']}\n\n")
            
            # Add problem (truncate before Final Answer Format Requirements)
            if data.get('problem'):
                f.write("### Problem\n\n")
                problem_text = data['problem']
                # Find the truncation point
                truncation_marker = "Final Answer Format Requirements:"
                truncation_index = problem_text.find(truncation_marker)
                if truncation_index != -1:
                    problem_text = problem_text[:truncation_index].strip()
                f.write(f"{problem_text}\n\n")
            
            # Add solution
            if data.get('solution'):
                f.write("### Solution\n\n")
                f.write(f"{data['solution']}\n\n")
            
            # Add answer
            if data.get('answer'):
                f.write("### Answer\n\n")
                f.write(f"{data['answer']}\n\n")
            
            f.write("---\n\n")

def main():
    # Parse command line arguments
    parser = argparse.ArgumentParser(description='Analyze problems with enhanced statistics and formatting')
    parser.add_argument('raw_dir', nargs='?', default='.',
                       help='Directory containing the raw data or multiple subject directories (default: current directory)')
    parser.add_argument('-o', '--output', default='sampled_problems.md',
                       help='Output markdown file (default: sampled_problems.md)')
    parser.add_argument('-n', '--num-samples', type=int, default=30,
                       help='Number of problems to sample (default: 30)')
    parser.add_argument('-d', '--difficulty', type=str, default=None,
                       help='Filter problems by difficulty level (e.g., "easy", "medium", "hard")')
    
    args = parser.parse_args()
    
    # Handle directory path - support both relative and absolute
    if os.path.isabs(args.raw_dir):
        parent_dir = args.raw_dir
    else:
        # Convert relative path to absolute based on current working directory
        parent_dir = os.path.abspath(args.raw_dir)
    
    # Print header with title and space
    print()
    
    # Detect directory structure
    structure_type, structure_info = detect_directory_structure(parent_dir)
    
    if structure_type == 'multiple':
        # Multiple subjects detected - process all subjects
        print("# 📊 Statistics Report")
        print()
        subject_names = structure_info
        print(f"🎯 Detected multiple subjects: {len(subject_names)} subjects found")
        print()
        
        # Process all subjects
        results = process_multiple_subjects(parent_dir, subject_names)
        
        # Create and display markdown table
        create_subjects_markdown_table(results)
        
        # Don't run sampling for multiple subjects
        return
    
    elif structure_type == 'single':
        # Single subject detected
        subject_name = structure_info
        root_dir = os.path.join(parent_dir, 'raw')
        # Print subject name in title case as header
        print(f"# {subject_name.replace('_', ' ').title()}")
        print()
        
    else:
        # Unknown structure, assume single subject format
        root_dir = os.path.join(parent_dir, 'raw')
        print(f"# {os.path.basename(parent_dir).replace('_', ' ').title()}")
        print()
    
    # Determine output file location for single subject
    if args.output == 'sampled_problems.md':  # Default case
        # Place default output in parent directory of raw dir
        output_file = Path(parent_dir) / args.output
    elif os.path.isabs(args.output):
        # Absolute path provided - use as-is
        output_file = Path(args.output)
    else:
        # Relative path provided - relative to current working directory
        output_file = Path(os.getcwd()) / args.output
    
    # Single subject processing
    print("## 📊 VERIFY STATUS STATISTICS\n")
    
    status_counts, total_files, missing_status = analyze_verify_status(root_dir)
    
    # Calculate alignment width for numbers
    max_num_width = max(len(f"{total_files:,}"), len(f"{missing_status:,}"))
    if status_counts:
        for status, count in status_counts.items():
            max_num_width = max(max_num_width, len(f"{count:,}"))
    
    print(f"🗂️ {total_files:>{max_num_width},} total files")
    
    if status_counts:
        for status, count in sorted(status_counts.items()):
            percentage = (count / total_files) * 100
            if status == 'success':
                print(f"✅ {count:>{max_num_width},} success ({percentage:.1f}%)")
            elif status == 'failure':
                print(f"❎ {count:>{max_num_width},} failure ({percentage:.1f}%)")
            elif status in ['empty', 'unknown']:
                print(f"⚠️ {count:>{max_num_width},} {status} ({percentage:.1f}%)\n\n")
    
    print(f"⚠️ {missing_status:,} missing verify_status")
    
    # Early exit for statistics-only mode
    if args.num_samples == 0:
        return
    
    success_files = find_success_log_files(root_dir, args.difficulty)
    
    sampled_data = []
    
    print("\n## ⚙️ PROCESSING FILES\n")
    
    # Show difficulty filter info if applied
    if args.difficulty:
        print(f"🎯 Filtering by difficulty: {args.difficulty}")
        print(f"📊 Found {len(success_files)} successful problems with '{args.difficulty}' difficulty\n")
    
    if len(success_files) < args.num_samples:
        print(f"⚠️  Warning: Only found {len(success_files)} files, sampling all of them.")
        sampled_files = success_files
    else:
        print(f"🎲 Randomly sampling {args.num_samples} files...\n")
        sampled_files = random.sample(success_files, args.num_samples)
    
    for i, log_file in enumerate(sampled_files, 1):
        # Extract concise path for display  
        concise_path = extract_problem_name(str(log_file.parent))
        print(f"🔄 [{i:2d}/{len(sampled_files)}] Processing: {concise_path}")
        
        # Load log data for thumbnail
        log_data = load_log_data(log_file)
        
        # Load generator output for problem, solution, answer
        generator_data = load_generator_output(log_file)
        
        if generator_data:
            combined_data = {
                'thumbnail': log_data.get('thumbnail') if log_data else None,
                'problem': generator_data.get('problem'),
                'solution': generator_data.get('solution'),
                'answer': generator_data.get('answer'),
                'source_path': str(log_file.parent)
            }
            sampled_data.append(combined_data)
        else:
            print(f"⚠️  Warning: Could not load generator_output.json for {log_file}")
    
    # Create markdown file
    print(f"\n📝 markdown file: {output_file}\n")
    create_markdown_file(sampled_data, output_file)
    
    # Print enhanced summary with new formatting
    print("\n## 🎯 SAMPLE SUMMARY")
    
    for i, data in enumerate(sampled_data, 1):
        problem_name = extract_problem_name(data['source_path'])
        thumbnail = data.get('thumbnail', 'N/A')
        
        print(f"{i:2d}. `{problem_name}`:")
        print(f"    - **Thumbnail**: {thumbnail}")
        if i < len(sampled_data):  # Don't add extra line after last item
            print()

if __name__ == "__main__":
    main()
