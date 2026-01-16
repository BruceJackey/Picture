#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
#=======================================================================================
  Description
  -----------

    Processes topics.md files containing bullet-pointed topic lists and generates
    corresponding topics.py files for use in problem_curator. The script performs
    comprehensive validation including:
    
    - Topic extraction from markdown bullet points (- or * styles)
    - Directory name sanitization and validation via field_directory_name module
    - Duplicate detection for both topics and generated directory names
    - Bullet point style consistency enforcement (no mixing - and *)
    - Quote removal and content cleaning
    
    Safety features include automatic backups, change previews showing which topics
    will be removed from the final output (due to validation failures or format issues),
    user confirmation before modifications, and preservation of non-topic content 
    (headers, empty lines). The script ensures data integrity by validating all topics 
    before making any file modifications.

#=======================================================================================
"""

import re
import sys
import unicodedata
from pathlib import Path
from collections import Counter

def get_md_topics_lines(mdfile):
    """get topics and formatted lines in markdown file."""
    from field_directory_name import check_directory_name, get_sanitized_field_directory_name
    
    topics, dirname_list = [], []
    lines = []
    bullet_styles_found = set()
    
    # Patterns for different bullet point styles
    dash_pattern = r'^-\s+'
    asterisk_pattern = r'^\*\s+'
    
    with open(mdfile, "r", encoding="utf-8") as f:
        for line in f:
            # Check for dash bullet points
            if re.match(dash_pattern, line):
                bullet_styles_found.add('-')
                if '"' in line:
                    print(f"Warning: Removing quotes from line: {line.strip()}")
                    line = re.sub('"', '', line)
                
                line = line.rstrip()
                lines.append(line + "\n")
                
                # Extract topic text (remove bullet point marker)
                topic = re.sub(dash_pattern, '', line).strip()
                topics.append(topic)
                
                # Generate and validate directory name
                dirname = get_sanitized_field_directory_name(topic)
                dirname_list.append(dirname)
                check_directory_name(dirname)
                
            # Check for asterisk bullet points
            elif re.match(asterisk_pattern, line):
                bullet_styles_found.add('*')
                if '"' in line:
                    print(f"Warning: Removing quotes from line: {line.strip()}")
                    line = re.sub('"', '', line)
                
                line = line.rstrip()
                lines.append(line + "\n")
                
                # Extract topic text (remove bullet point marker)
                topic = re.sub(asterisk_pattern, '', line).strip()
                topics.append(topic)
                
                # Generate and validate directory name
                dirname = get_sanitized_field_directory_name(topic)
                dirname_list.append(dirname)
                check_directory_name(dirname)
                
            # Keep headers (lines starting with #)
            elif re.match('^#', line):
                lines.append(line.rstrip() + "\n")
                
            # Keep empty/whitespace lines
            elif re.match(r"^\s*$", line):
                lines.append(line)
                
            # Keep any other non-topic lines as-is
            else:
                lines.append(line.rstrip() + "\n")
                                                                                        
    # Check for mixed bullet point styles
    if len(bullet_styles_found) > 1:
        styles = ', '.join([f"'{style} '" for style in sorted(bullet_styles_found)])
        print(f"ERROR: Mixed bullet point styles found: {styles}")
        print("All bullet points must use the same style throughout the file.")
        print("Either use all '- ' (dashes) OR all '* ' (asterisks), not both.")
        sys.exit("Fix inconsistent bullet point styles before running this script again.")
    
    # Report which style was found
    if bullet_styles_found:
        style = list(bullet_styles_found)[0]
        print(f"Bullet point style detected: '{style} '")
    
    # Check for duplicate topics
    if len(topics) != len(set(topics)):
        duplicates = [item for item, count in Counter(topics).items() if count > 1]
        print("ERROR: Duplicate topics found:")
        for item in duplicates:
            print(f"  - {item}")
        sys.exit("Fix duplicate topics before running this script again.")        

    # Check for duplicate directory names
    if len(dirname_list) != len(set(dirname_list)):
        duplicates = [item for item, count in Counter(dirname_list).items() if count > 1]
        print("ERROR: Duplicate directory names found:")
        for item in duplicates:
            print(f"  - {item}")
        sys.exit("Fix duplicate directory names before running this script again.")
        
    # Validation message
    if topics:
        print(f"Successfully processed {len(topics)} topics from {mdfile}")
    else:
        print(f"WARNING: No topics found in {mdfile}. Check bullet point format.")
        print("Expected bullet points starting with '- ' or '* '")

    return topics, lines


def confirm_changes(original_topics, new_topics, removed_items):
    """Ask user to confirm changes, especially when items are being removed."""
    print("\n" + "="*60)
    print("CHANGE SUMMARY:")
    print("="*60)
    print(f"Original topics found: {len(original_topics)}")
    print(f"New topics to keep: {len(new_topics)}")
    
    if removed_items:
        print(f"⚠️  ITEMS TO BE REMOVED: {len(removed_items)}")
        print("\nThe following items will be PERMANENTLY REMOVED:")
        for item in removed_items:
            print(f"  - {item}")
        print("\n⚠️  WARNING: This action cannot be undone!")
    
    if len(new_topics) == 0:
        print("\n🚨 CRITICAL WARNING: ALL TOPICS WILL BE DELETED!")
        print("This will completely empty your topics.md file.")
    
    print("="*60)
    
    # Get user confirmation
    while True:
        if removed_items or len(new_topics) == 0:
            response = input("\n❓ Do you want to proceed with these changes? (yes/no): ").strip().lower()
        else:
            response = input("\n❓ Proceed with processing? (yes/no): ").strip().lower()
        
        if response in ['yes', 'y']:
            return True
        elif response in ['no', 'n']:
            print("❌ Operation cancelled by user.")
            return False
        else:
            print("Please enter 'yes' or 'no'")

def backup_file(filepath):
    """Create a backup of the original file in /tmp/ directory."""
    import shutil
    from datetime import datetime
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = Path(filepath).name
    backup_filename = f"{filename}.backup_{timestamp}"
    backup_path = Path("/tmp") / backup_filename
    
    try:
        shutil.copy2(filepath, backup_path)
        print(f"✅ Backup created: {backup_path}")
        return backup_path
    except Exception as e:
        print(f"⚠️  WARNING: Could not create backup in /tmp/: {e}")
        # Fallback to current directory
        fallback_path = Path(str(filepath) + f".backup_{timestamp}")
        shutil.copy2(filepath, fallback_path)
        print(f"✅ Backup created (fallback): {fallback_path}")
        return fallback_path

def main(topic_dir):
    """Main function to process markdown file and create Python topics file."""
    try:
        mdfile = Path(topic_dir) / "topics.md"
        pyfile = Path(topic_dir) / "topics.py"
        
        # Check if input file exists
        if not mdfile.exists():
            sys.exit(f"ERROR: File {mdfile} does not exist.")
        
        # Read original content for comparison
        original_content = []
        original_topics = []
        with open(mdfile, "r", encoding="utf-8") as f:
            original_content = f.readlines()
        
        # Extract original topics for comparison
        dash_pattern = r'^-\s+'
        asterisk_pattern = r'^\*\s+'
        for line in original_content:
            if re.match(dash_pattern, line):
                topic = re.sub(dash_pattern, '', line).strip()
                original_topics.append(topic)
            elif re.match(asterisk_pattern, line):
                topic = re.sub(asterisk_pattern, '', line).strip()
                original_topics.append(topic)
        
        print(f"📖 Processing {mdfile}...")
        print(f"📊 Original file contains {len(original_topics)} topics")
        
        topics, lines = get_md_topics_lines(mdfile)
        
        # Compare original vs new topics
        original_set = set(original_topics)
        new_set = set(topics)
        removed_items = sorted(original_set - new_set)
        
        # Show changes and get confirmation
        if not confirm_changes(original_topics, topics, removed_items):
            sys.exit("Operation cancelled.")
        
        # Create backup before making changes
        if topics != original_topics or removed_items:
            backup_path = backup_file(mdfile)
        
        # Only write back to markdown if we found topics
        if topics:
            # Write cleaned markdown back to file
            with open(mdfile, "w", encoding="utf-8") as f:
                for line in lines:
                    f.write(line)
            print(f"✅ Cleaned markdown written back to {mdfile}")
            
            # Create Python topics file
            with open(pyfile, "w", encoding="utf-8") as f:
                f.write("#!/usr/bin/env python\n# -*- coding: utf-8 -*-\n\n")
                f.write("topics = [\n")
                if len(topics) == 1:
                    f.write(f'    "{topics[0]}"\n')
                else:
                    for topic in topics[:-1]:
                        f.write(f'    "{topic}",\n')
                    f.write(f'    "{topics[-1]}"\n')
                f.write(']\n')
            print(f'✅ SUCCESS: {len(topics)} topics saved to {pyfile}')
        else:
            print("❌ ERROR: No topics found. Python file not created.")
            print("Your original file has been preserved.")
            
    except KeyboardInterrupt:
        print("\n\n❌ Operation interrupted by user (Ctrl+C)")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ UNEXPECTED ERROR: {str(e)}")
        print("Your original file should be preserved.")
        sys.exit(f"ERROR: {str(e)}")

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python create_py_topics.py <topic_directory>")
        print("Example: python create_py_topics.py .")
        print("\n⚠️  IMPORTANT: This script will modify your topics.md file!")
        print("Make sure you have a backup or use version control.")
        sys.exit(1)
    
    print("🔧 TOPICS.MD PROCESSOR")
    print("=" * 40)
    print("⚠️  This tool will analyze and potentially modify your topics.md file.")
    print("📋 It will show you exactly what changes will be made before proceeding.")
    print("💾 Automatic backups will be created for safety.")
    print("=" * 40)

    main(sys.argv[1])
