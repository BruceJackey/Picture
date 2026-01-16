#!/usr/bin/env python3
"""
Script to extract tool-level information from tool collection JSON files,
cluster them by normalized tool_name, merge their information, and extract
domain/subdomain/tool hierarchy structure.
"""

import json
import csv
from pathlib import Path
from typing import Dict, List, Any, Optional
from collections import defaultdict
import re


def normalize_tool_name(name: str) -> str:
    """Normalize tool name: replace special characters (including slashes) with underscores."""
    if not name:
        return ""
    # Replace special characters (including slashes) with underscores
    normalized = re.sub(r'[<>:"/\\|?*.]', '_', name)
    return normalized


def normalize_node_name(name: str) -> str:
    """Normalize node name for node_id construction."""
    if not name:
        return ""
    # Use lowercase and replace spaces/special chars with underscores
    normalized = name.lower().replace(" ", "_")
    normalized = re.sub(r'[<>:"/\\|?*.]', '_', normalized)
    # Remove multiple underscores
    while "__" in normalized:
        normalized = normalized.replace("__", "_")
    return normalized.strip("_")


def sanitize_filename(name: str) -> str:
    """Convert a tool name to a safe filename."""
    # Replace invalid filename characters with underscores
    name = re.sub(r'[<>:"/\\|?*.]', '_', name)
    # Remove leading/trailing spaces and dots
    name = name.strip('. ')
    # Limit length
    if len(name) > 200:
        name = name[:200]
    return name


def construct_node_id(node_type: str, node_name: str, parent_node_id: str = None) -> str:
    """Construct node_id based on node_type, node_name and parent_node_id."""
    normalized_name = normalize_node_name(node_name)
    
    if node_type == "domain":
        return f"domain-{normalized_name}"
    elif node_type == "subdomain":
        if parent_node_id:
            return f"subdomain-{'-'.join(parent_node_id.split('-')[1:])}-{normalized_name}"
        else:
            # Should not happen, but handle gracefully
            return f"subdomain-{normalized_name}"
    elif node_type == "tool":
        if parent_node_id:
            return f"tool-{'-'.join(parent_node_id.split('-')[1:])}-{normalized_name}"
        else:
            # Should not happen, but handle gracefully
            return f"tool-{normalized_name}"
    else:
        raise ValueError(f"Unknown node_type: {node_type}")


def extract_tool_with_schema(tool: Dict[str, Any], metadata: Dict[str, Any], source_file: str, folder_domain_map: Dict[str, Dict[str, str]] = None) -> Dict[str, Any]:
    """Extract tool information according to the specified schema."""
    # Get metadata values
    unit = metadata.get('unit', {})
    
    # Extract folder name from source_file path (e.g., "A1/A1-01.json" -> "A1")
    # source_file is relative to tools_dir, so we can use Path to extract the first part
    folder_name = Path(source_file).parts[0] if Path(source_file).parts else None
    
    # Get domain/subdomain from folder_domain_map if available, otherwise fall back to metadata
    domain_name = None
    subdomain_name = None
    
    if folder_domain_map and folder_name and folder_name in folder_domain_map:
        domain_name = folder_domain_map[folder_name].get('domain')
        subdomain_name = folder_domain_map[folder_name].get('subdomain')
    else:
        # Fall back to metadata if folder_domain_map is not available or folder not found
        leaf_cluster = metadata.get('leaf_cluster', {})
        domain_name = leaf_cluster.get('domain')
        subdomain_name = leaf_cluster.get('leaf_cluster_name')
    
    # Build domain/subdomain/capability as a single dict to preserve relationships
    domain_info = {
        'domain_name': domain_name,
        'subdomain_name': subdomain_name,
        'capability_name': unit.get('unit_name'),
    }
    
    # Build the extracted tool object with all required fields
    extracted = {
        'domain_info': domain_info,  # Store as a single dict
        'tool_name': tool.get('name'),
        'original_profile': tool.get('one_line_profile'),
        'original_description': tool.get('detailed_description'),
        'subtask_category': tool.get('subtask_category'),
        'application_level': tool.get('application_level'),
        'primary_language': tool.get('primary_language'),
        'tool_unique_key': normalize_tool_name(tool.get('repo_url').replace('https://github.com/', '')),
        'repo_url': tool.get('repo_url'),
        'help_urls': tool.get('help_website'),  # Map help_website to help_urls
        'license': tool.get('license'),
        'tags': tool.get('tags'),
        'source_file': source_file,
        # Fields that don't exist in source - set to null
        'code_language_tags': None,
        'version_tag': None,
        'dockerfile': None,
        'docker_image_uri': None,
        'avatar_url': None,
        'mcp_url': None,
        'last_commit_id': None,
        'last_commit_time': None,
        'primary_build_type': None,
        'usage_entry_command': None,
        'github_stars': None,
        'github_forks': None,
        'github_watchers': None,
        'github_issues': None,
        'repo_has_setup': None,
        'repo_has_pyproject_toml': None,
        'repo_has_cmakelists': None,
        'repo_has_makefile': None,
        'repo_has_requirements_txt': None,
    }
    
    return extracted


def merge_tools(tools: List[Dict[str, Any]], normalized_unique_key: str) -> Dict[str, Any]:
    """Merge multiple tool records into one."""
    if not tools:
        return {}
    
    if len(tools) == 1:
        tool = tools[0].copy()
        # Convert domain_info to list (preserving the dict structure)
        domain_info = tool.get('domain_info', {})
        tool['domain_info'] = [domain_info] if domain_info and any(domain_info.values()) else []
        tool['source_file'] = [tool['source_file']] if tool.get('source_file') else []
        # Store original tool_name
        original_name = tool.get('tool_name', '')
        tool['original_names'] = [original_name] if original_name else []
        # Set normalized tool_name
        tool['tool_unique_key'] = normalized_unique_key
        return tool
    
    # Start with the first tool as base
    merged = tools[0].copy()
    
    # Collect unique domain_info dicts (preserving domain/subdomain/capability relationships)
    domain_info_set = set()  # Use set of tuples for deduplication
    source_files = set()
    tags = set()
    help_urls = set()
    original_names = set()
    
    # Collect all values
    for tool in tools:
        # Collect domain_info as a tuple for deduplication, then convert back to dict
        domain_info = tool.get('domain_info', {})
        if domain_info and any(domain_info.values()):
            # Create a tuple key for deduplication
            domain_key = (
                domain_info.get('domain_name'),
                domain_info.get('subdomain_name'),
                domain_info.get('capability_name')
            )
            domain_info_set.add(domain_key)
        
        if tool.get('source_file'):
            source_files.add(tool['source_file'])
        if tool.get('tags'):
            if isinstance(tool['tags'], list):
                tags.update(tool['tags'])
            else:
                tags.add(tool['tags'])
        if tool.get('help_urls'):
            if isinstance(tool['help_urls'], list):
                help_urls.update(tool['help_urls'])
            else:
                help_urls.add(tool['help_urls'])
        # Collect original tool names
        original_name = tool.get('tool_name', '')
        if original_name:
            original_names.add(original_name)
    
    # Convert domain_info_set back to list of dicts, sorted for consistency
    domain_info_list = [
        {
            'domain_name': d,
            'subdomain_name': s,
            'capability_name': c
        }
        for d, s, c in sorted(domain_info_set)
    ]
    
    # Update merged tool with lists
    merged['domain_info'] = domain_info_list
    merged['source_file'] = sorted(list(source_files))
    merged['tags'] = sorted(list(tags))
    merged['help_urls'] = sorted(list(help_urls))
    merged['original_names'] = sorted(list(original_names))
    
    # Set normalized tool_name
    merged['tool_unique_key'] = normalized_unique_key

    # For other fields, prefer non-null values
    # If there are conflicts, use the first non-null value
    for tool in tools[1:]:
        for key, value in tool.items():
            if key not in ['domain_info', 'source_file', 'tags', 'help_urls', 'tool_unique_key']:
                if merged.get(key) is None and value is not None:
                    merged[key] = value
                # If both have values and they differ, keep the first one
                # (or you could implement more sophisticated merging logic)
    
    return merged


def collect_all_tags(merged_tools: List[Dict[str, Any]], existing_all_tags: Path = None) -> List[Dict[str, Any]]:
    """Collect all tags (capability_name, primary_language, tags) from merged tools, deduplicate and categorize."""
    print(f"\nCollecting all tags from {len(merged_tools)} merged tools...")
    
    # Use dictionaries to store tag -> set of tool names for counting
    capability_tags = defaultdict(set)  # tag -> set of tool names
    primary_language_tags = defaultdict(set)  # tag -> set of tool names
    general_tags = defaultdict(set)  # tag -> set of tool names
    
    existing_capability_tags = set()
    existing_primary_language_tags = set()
    existing_general_tags = set()
    if existing_all_tags and existing_all_tags.exists():
        with open(existing_all_tags, 'r', encoding='utf-8') as f:
            existing_all_tags = json.load(f)
        existing_capability_tags = set()
        existing_primary_language_tags = set()
        existing_general_tags = set()
        for tag in existing_all_tags:
            if tag.get('type') == 'capability':
                existing_capability_tags.add(tag.get('original_value'))
            elif tag.get('type') == 'primary language':
                existing_primary_language_tags.add(tag.get('original_value'))
            elif tag.get('type') == 'general':
                existing_general_tags.add(tag.get('original_value'))
    
    for tool_data in merged_tools:
        try:
            tool_name = tool_data.get('tool_name', '')
            
            # Collect capability_name from domain_info list
            domain_info_list = tool_data.get('domain_info', [])
            for domain_info in domain_info_list:
                if domain_info and isinstance(domain_info, dict):
                    capability_name = domain_info.get('capability_name')
                    if capability_name and isinstance(capability_name, str) and capability_name.strip():
                        capability_tags[capability_name.strip()].add(tool_name)
            
            # Collect primary_language
            primary_language = tool_data.get('primary_language')
            if primary_language and isinstance(primary_language, str) and primary_language.strip():
                primary_language_tags[primary_language.strip()].add(tool_name)
            
            # Collect tags (could be a list or single value)
            tags = tool_data.get('tags')
            if tags:
                if isinstance(tags, list):
                    for tag in tags:
                        if tag and isinstance(tag, str) and tag.strip():
                            general_tags[tag.strip()].add(tool_name)
                elif isinstance(tags, str) and tags.strip():
                    general_tags[tags.strip()].add(tool_name)
        
        except Exception as e:
            print(f"  Error collecting tags from tool {tool_data.get('tool_name', 'unknown')}: {e}")
    
    # Convert to list of dictionaries with type, original_value and tool_count
    all_tags = existing_all_tags.copy() if existing_all_tags else []
    all_tags = {tag['original_value']: tag for tag in all_tags}
    
    # Add capability tags
    for tag in sorted(capability_tags.keys()):
        if tag not in existing_capability_tags:
            all_tags[tag] = {
                'type': 'capability',
                'original_value': tag,
                'tag_name': tag,
                'tool_count': len(capability_tags[tag])
            }
        else:
            all_tags[tag]['tool_count'] += len(capability_tags[tag])
    
    # Add primary language tags
    for tag in sorted(primary_language_tags.keys()):
        if tag not in existing_primary_language_tags:
            all_tags[tag] = {
                'type': 'primary language',
                'original_value': tag,
                'tag_name': tag,
                'tool_count': len(primary_language_tags[tag])
            }
        else:
            all_tags[tag]['tool_count'] += len(primary_language_tags[tag])
    
    # Add general tags
    for tag in sorted(general_tags.keys()):
        if tag not in existing_general_tags:
            all_tags[tag] = {
            'type': 'general',
            'original_value': tag,
            'tag_name': tag,
            'tool_count': len(general_tags[tag])
        }
        else:
            all_tags[tag]['tool_count'] += len(general_tags[tag])
    
    all_tags = list(all_tags.values())
    
    # Calculate average tool counts
    capability_avg = sum(len(tools) for tools in capability_tags.values()) / len(capability_tags) if capability_tags else 0
    language_avg = sum(len(tools) for tools in primary_language_tags.values()) / len(primary_language_tags) if primary_language_tags else 0
    
    print(f"\nCollected tags:")
    print(f"  Capability tags: {len(capability_tags)} (average tool count: {capability_avg:.2f})")
    print(f"  Primary language tags: {len(primary_language_tags)} (average tool count: {language_avg:.2f})")
    print(f"  General tags: {len(general_tags)}")
    print(f"  Total tags: {len(all_tags)}")
    
    return all_tags


def extract_tool_index_structure(merged_tools: List[Dict[str, Any]], existing_tool_index_structure: Path = None, existing_clustered_tools_dirs: List[Path] = None) -> Dict[str, Any]:
    """Extract domain/subdomain/tool hierarchy from merged tools."""
    print(f"\nExtracting tool index structure from {len(merged_tools)} merged tools...")
    
    # Build hierarchy structure
    domains = {}  # domain_name -> domain_node
    subdomains = {}  # (domain_name, subdomain_name) -> subdomain_node
    tools = []  # List of tool nodes
    
    domain_order = {}  # Track order for domains
    subdomain_order = defaultdict(lambda: defaultdict(int))  # Track order for subdomains
    tool_order = defaultdict(lambda: defaultdict(int))  # Track order for tools

    if existing_tool_index_structure and existing_tool_index_structure.exists():
        with open(existing_tool_index_structure, 'r', encoding='utf-8') as f:
            existing_tool_index_structure = json.load(f)
        existing_domains_list = existing_tool_index_structure.get('domains', [])
        existing_subdomains_list = existing_tool_index_structure.get('subdomains', [])
        tools = existing_tool_index_structure.get('tools', [])
        
        # Convert existing domains to dict by node_name
        domains = {domain['node_name']: domain for domain in existing_domains_list}
        
        # Convert existing subdomains to dict by (domain_name, subdomain_name) tuple
        # Need to find parent domain name for each subdomain
        domain_id_to_name = {d['node_id']: d['node_name'] for d in existing_domains_list}
        for subdomain in existing_subdomains_list:
            parent_id = subdomain.get('parent_node_id')
            if parent_id:
                domain_name = domain_id_to_name.get(parent_id)
                if domain_name:
                    subdomain_name = subdomain.get('node_name')
                    key = (domain_name, subdomain_name)
                    subdomains[key] = subdomain
    
    for tool_data in merged_tools:
        try:
            tool_name = tool_data.get('tool_unique_key', '')
            domain_info_list = tool_data.get('domain_info', [])
            
            # Process each domain/subdomain/capability combination
            for domain_info in domain_info_list:
                if not domain_info:
                    continue
                
                domain_name = domain_info.get('domain_name')
                subdomain_name = domain_info.get('subdomain_name')
                
                if not domain_name or not subdomain_name:
                    continue
                
                # Create or get domain node
                if domain_name not in domains:
                    domain_node_id = construct_node_id("domain", domain_name)
                    domains[domain_name] = {
                        'node_id': domain_node_id,
                        'parent_node_id': None,
                        'node_type': 'domain',
                        'node_name': domain_name,
                        'node_order': len(domains),
                        'extra_information': json.dumps({'tool_count': 0, 'subdomain_count': 0}, ensure_ascii=False)
                    }
                    domain_order[domain_name] = len(domains) - 1
                
                # Create or get subdomain node
                key = (domain_name, subdomain_name)
                if key not in subdomains:
                    domain_node_id = domains[domain_name]['node_id']
                    subdomain_node_id = construct_node_id("subdomain", subdomain_name, domain_node_id)
                    subdomains[key] = {
                        'node_id': subdomain_node_id,
                        'parent_node_id': domain_node_id,
                        'node_type': 'subdomain',
                        'node_name': subdomain_name,
                        'node_order': subdomain_order[domain_name][subdomain_name],
                        'extra_information': json.dumps({'tool_count': 0}, ensure_ascii=False)
                    }
                    subdomain_order[domain_name][subdomain_name] = len(subdomain_order[domain_name])
                    
                    # Update domain's subdomain_count
                    domain_extra = json.loads(domains[domain_name]['extra_information'])
                    domain_extra['subdomain_count'] = domain_extra.get('subdomain_count', 0) + 1
                    domains[domain_name]['extra_information'] = json.dumps(domain_extra, ensure_ascii=False)
                
                # Create tool node
                subdomain_node_id = subdomains[key]['node_id']
                tool_node_id = construct_node_id("tool", tool_name, subdomain_node_id)
                
                # Store tool information
                tool_node = {
                    'node_id': tool_node_id,
                    'parent_node_id': subdomain_node_id,
                    'node_type': 'tool',
                    'node_name': tool_name,
                    'node_order': tool_order[subdomain_node_id][tool_name],
                    'extra_information': json.dumps({
                        'tool_unique_key': tool_data.get('tool_unique_key'),
                        'original_names': tool_data.get('original_names', []),
                        'repo_url': tool_data.get('repo_url'),
                        'one_line_profile': tool_data.get('one_line_profile'),
                    }, ensure_ascii=False)
                }
                tools.append(tool_node)
                tool_order[subdomain_node_id][tool_name] = len(tool_order[subdomain_node_id])
                
                # Update counts
                domain_extra = json.loads(domains[domain_name]['extra_information'])
                domain_extra['tool_count'] = domain_extra.get('tool_count', 0) + 1
                domains[domain_name]['extra_information'] = json.dumps(domain_extra, ensure_ascii=False)
                subdomains[key]['extra_information'] = json.dumps({
                    'tool_count': json.loads(subdomains[key]['extra_information']).get('tool_count', 0) + 1
                }, ensure_ascii=False)
            
        except Exception as e:
            print(f"  Error processing tool {tool_data.get('tool_name', 'unknown')}: {e}")
    
    # Convert to lists
    domain_list = list(domains.values())
    subdomain_list = list(subdomains.values())
    
    # Build domain -> subdomains mapping (by node_id)
    domain_to_subdomains = {}
    for subdomain in subdomain_list:
        parent_id = subdomain.get('parent_node_id')
        if parent_id:
            if parent_id not in domain_to_subdomains:
                domain_to_subdomains[parent_id] = []
            domain_to_subdomains[parent_id].append(subdomain.get('node_name', ''))
    
    # Build subdomain -> capabilities mapping (by node_id)
    # Process both merged_tools and existing_clustered_tools to extract capabilities for each subdomain
    subdomain_to_capabilities = {}
    
    # Collect all tools to process (merged_tools + existing tools)
    all_tools_to_process = list(merged_tools)
    
    # Load existing tools from existing_clustered_tools_dirs if provided
    if existing_clustered_tools_dirs:
        print(f"  Loading existing tools from {len(existing_clustered_tools_dirs)} directories for capability mapping...")
        existing_tools_count = 0
        for existing_clustered_tools_dir in existing_clustered_tools_dirs:
            existing_dir = Path(existing_clustered_tools_dir)
            if not existing_dir.exists():
                continue
            for subdir in existing_dir.iterdir():
                if subdir.is_dir() and subdir.name != '_summary':
                    for json_file in subdir.rglob('*.json'):
                        if json_file.name == '_summary.json' or json_file.name == 'invalid.json':
                            continue
                        try:
                            with open(json_file, 'r', encoding='utf-8') as f:
                                existing_tool = json.load(f)
                            all_tools_to_process.append(existing_tool)
                            existing_tools_count += 1
                        except Exception as e:
                            continue
        print(f"  Loaded {existing_tools_count} existing tools for capability mapping")
    
    # Process all tools to extract capabilities
    for tool_data in all_tools_to_process:
        try:
            domain_info_list = tool_data.get('domain_info', [])
            if not isinstance(domain_info_list, list):
                domain_info_list = [domain_info_list] if domain_info_list else []
            
            for domain_info in domain_info_list:
                if not domain_info or not isinstance(domain_info, dict):
                    continue
                
                domain_name = domain_info.get('domain_name')
                subdomain_name = domain_info.get('subdomain_name')
                capability_name = domain_info.get('capability_name')
                
                if not domain_name or not subdomain_name or not capability_name:
                    continue
                
                # Find subdomain node_id
                key = (domain_name, subdomain_name)
                if key in subdomains:
                    subdomain_node_id = subdomains[key]['node_id']
                    if subdomain_node_id not in subdomain_to_capabilities:
                        subdomain_to_capabilities[subdomain_node_id] = set()
                    subdomain_to_capabilities[subdomain_node_id].add(capability_name)
        except Exception as e:
            print(f"  Error extracting capabilities for tool {tool_data.get('tool_name', 'unknown')}: {e}")
    
    # Convert sets to sorted lists
    for subdomain_id in subdomain_to_capabilities:
        subdomain_to_capabilities[subdomain_id] = sorted(list(subdomain_to_capabilities[subdomain_id]))
    
    print(f"\nExtracted structure:")
    print(f"  Domains: {len(domain_list)}")
    print(f"  Subdomains: {len(subdomain_list)}")
    print(f"  Tools: {len(tools)}")
    print(f"  Domain->Subdomain mappings: {len(domain_to_subdomains)}")
    print(f"  Subdomain->Capability mappings: {len(subdomain_to_capabilities)}")
    
    return {
        'domains': domain_list,
        'subdomains': subdomain_list,
        'tools': tools,
        'domain_to_subdomains': domain_to_subdomains,
        'subdomain_to_capabilities': subdomain_to_capabilities,
        'summary': {
            'total_domains': len(domain_list),
            'total_subdomains': len(subdomain_list),
            'total_tools': len(tools)
        }
    }


def load_tool_build_results_csv(csv_files: List[Path]) -> Dict[str, Dict[str, Any]]:
    """
    Load tool build results from CSV files specified in config.
    
    Args:
        csv_files: List of CSV file paths to load
    
    Returns a dictionary mapping tool_unique_key to CSV row data.
    """
    if not csv_files:
        return {}
    
    print(f"\nLoading tool build results from {len(csv_files)} CSV file(s)...")
    
    build_results = {}  # tool_unique_key -> CSV row data
    
    for csv_file_path in csv_files:
        csv_file = Path(csv_file_path)
        if not csv_file.exists():
            print(f"  Warning: CSV file not found: {csv_file}")
            continue
        
        print(f"  Processing {csv_file.name}...")
        try:
            with open(csv_file, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                row_count = 0
                for row in reader:
                    repo_url = row.get('repo_url', '').strip()
                    if not repo_url:
                        continue
                    
                    # Normalize repo_url to tool_unique_key (same as extract_tool_with_schema)
                    tool_unique_key = normalize_tool_name(repo_url.replace('https://github.com/', ''))
                    
                    if tool_unique_key:
                        # Store the row data (will overwrite if duplicate, keeping the last one)
                        build_results[tool_unique_key] = row
                        row_count += 1
                
                print(f"    Loaded {row_count} tool records from {csv_file.name}")
        except Exception as e:
            print(f"    Error processing {csv_file.name}: {e}")
            continue
    
    print(f"  Total unique tools loaded from CSV: {len(build_results)}")
    return build_results


def merge_build_results_into_tool(tool: Dict[str, Any], build_result: Dict[str, Any]) -> Dict[str, Any]:
    """
    Merge CSV build result data into a tool schema dictionary.
    
    Maps CSV columns to tool schema fields.
    """
    # Helper function to safely parse JSON strings from CSV
    def parse_json_field(value: str) -> Any:
        if not value or value.strip() == '':
            return None
        try:
            return json.loads(value)
        except (json.JSONDecodeError, TypeError):
            return value
    
    # Helper function to convert string boolean to boolean or None
    def parse_bool(value: str) -> Optional[bool]:
        if not value or value.strip() == '':
            return None
        value_lower = value.strip().lower()
        if value_lower in ('1', 'true', 'yes'):
            return True
        elif value_lower in ('0', 'false', 'no'):
            return False
        return None
    
    # Helper function to convert string number to int or None
    def parse_int(value: str) -> Optional[int]:
        if not value or value.strip() == '':
            return None
        try:
            return int(value.strip())
        except (ValueError, TypeError):
            return None
    
    # Map CSV columns to tool schema fields
    # Only update fields that are currently None or if CSV has a value
    
    # code_language_tags: map from language_list (JSON string)
    if build_result.get('language_list'):
        language_list = parse_json_field(build_result['language_list'])
        if language_list is not None:
            tool['code_language_tags'] = language_list
    
    # version_tag
    if build_result.get('version_tag'):
        tool['version_tag'] = build_result['version_tag'].strip() or None
    
    # dockerfile
    if build_result.get('dockerfile'):
        tool['dockerfile'] = build_result['dockerfile'].strip() or None
    
    # docker_image_uri
    if build_result.get('docker_image_uri'):
        tool['docker_image_uri'] = build_result['docker_image_uri'].strip() or None
    
    if build_result.get('docker_image_id'):
        tool['docker_image_id'] = build_result['docker_image_id'].strip() or None
    
    # avatar_url
    if build_result.get('avatar_url'):
        tool['avatar_url'] = build_result['avatar_url'].strip() or None
    
    # mcp_url: not in CSV, leave as None
    
    # last_commit_id
    if build_result.get('last_commit_id'):
        tool['last_commit_id'] = build_result['last_commit_id'].strip() or None
    
    # last_commit_time: map from last_commit_date
    if build_result.get('last_commit_date'):
        tool['last_commit_time'] = build_result['last_commit_date'].strip() or None
    
    # primary_build_type: map from build_type (JSON string)
    if build_result.get('build_type'):
        build_type = parse_json_field(build_result['build_type'])
        if build_type is not None:
            tool['primary_build_type'] = build_type
    
    # usage_entry_command
    if build_result.get('usage_entry_command'):
        tool['usage_entry_command'] = build_result['usage_entry_command'].strip() or None
    
    # GitHub stats
    if build_result.get('stars'):
        tool['github_stars'] = parse_int(build_result['stars'])
    if build_result.get('forks'):
        tool['github_forks'] = parse_int(build_result['forks'])
    if build_result.get('watchers'):
        tool['github_watchers'] = parse_int(build_result['watchers'])
    if build_result.get('open_issues'):
        tool['github_issues'] = parse_int(build_result['open_issues'])
    
    # Repository metadata flags
    if build_result.get('has_setup_py'):
        tool['repo_has_setup'] = parse_bool(build_result['has_setup_py'])
    if build_result.get('has_pyproject_toml'):
        tool['repo_has_pyproject_toml'] = parse_bool(build_result['has_pyproject_toml'])
    if build_result.get('has_cmakelists'):
        tool['repo_has_cmakelists'] = parse_bool(build_result['has_cmakelists'])
    if build_result.get('has_makefile'):
        tool['repo_has_makefile'] = parse_bool(build_result['has_makefile'])
    if build_result.get('has_requirements_txt'):
        tool['repo_has_requirements_txt'] = parse_bool(build_result['has_requirements_txt'])
    
    # Optionally update other fields if they're missing in tool but present in CSV
    # (but don't overwrite existing values)
    if not tool.get('original_profile') and build_result.get('one_line_profile'):
        tool['original_profile'] = build_result['one_line_profile'].strip() or None
    
    if not tool.get('original_description') and build_result.get('detailed_description'):
        tool['original_description'] = build_result['detailed_description'].strip() or None
    
    if not tool.get('primary_language') and build_result.get('primary_language'):
        tool['primary_language'] = build_result['primary_language'].strip() or None
    
    if not tool.get('license') and build_result.get('license'):
        tool['license'] = build_result['license'].strip() or None
    
    # help_urls: map from help_url (could be a single URL or JSON array)
    if build_result.get('help_url'):
        help_url = build_result['help_url'].strip()
        if help_url:
            parsed_help_url = parse_json_field(help_url)
            if parsed_help_url is not None:
                # If it's a list, use it; otherwise wrap in a list
                if isinstance(parsed_help_url, list):
                    tool['help_urls'] = parsed_help_url
                else:
                    tool['help_urls'] = [parsed_help_url]
            else:
                tool['help_urls'] = [help_url]
    
    # tags: parse if it's a JSON string
    if build_result.get('tags'):
        tags = parse_json_field(build_result['tags'])
        if tags is not None:
            tool['tags'] = tags
    
    return tool




def extract_folder_domain_map_from_tools(tools_dir: Path) -> Dict[str, Dict[str, str]]:
    """
    Extract folder name to domain/subdomain mapping from tools directory.
    
    Scans all subdirectories in tools_dir and extracts domain/subdomain information
    from the first JSON file found in each folder's metadata.
    
    Args:
        tools_dir: Path to the tools directory containing subdirectories with JSON files
    
    Returns:
        Dictionary mapping folder names to {domain, subdomain} dictionaries
    """
    print(f"\nStep 0: Extracting folder to domain/subdomain mapping from {tools_dir}...")
    
    folder_domain_map = {}
    
    # Get all subdirectories in tools_dir
    if not tools_dir.exists():
        print(f"  Warning: Tools directory not found at {tools_dir}")
        return folder_domain_map
    
    # Find all subdirectories (folders)
    subdirs = [d for d in tools_dir.iterdir() if d.is_dir()]
    
    print(f"  Found {len(subdirs)} subdirectories to scan")
    
    for subdir in sorted(subdirs):
        folder_name = subdir.name
        
        # Skip special directories like 'csv', 'deepmodeling', etc. if needed
        # For now, we'll try to process all directories
        
        # Find JSON files in this subdirectory
        json_files = list(subdir.glob('*.json'))
        
        if not json_files:
            print(f"  Warning: No JSON files found in {folder_name}")
            continue
        
        # Use the first JSON file to extract domain/subdomain
        json_file = json_files[0]
        
        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            metadata = data.get('metadata', {})
            leaf_cluster = metadata.get('leaf_cluster', {})
            
            domain = leaf_cluster.get('domain')
            subdomain = leaf_cluster.get('leaf_cluster_name')
            
            if domain and subdomain:
                folder_domain_map[folder_name] = {
                    'domain': domain,
                    'subdomain': subdomain
                }
                print(f"  ✓ {folder_name}: {domain} / {subdomain}")
            else:
                print(f"  ⚠ {folder_name}: Missing domain or subdomain in metadata")
        
        except Exception as e:
            print(f"  ✗ Error processing {folder_name}/{json_file.name}: {e}")
    
    print(f"\n  Extracted mapping for {len(folder_domain_map)} folders")
    return folder_domain_map


def extract_and_cluster_tools(tools_dir: Path,
    output_dir: Path,
    update_dir: Path = None,
    folder_domain_map: Dict[str, Dict[str, str]] = None,
    csv_files: List[Path] = None,
    existing_clustered_tools_dirs: List[Path] = []) -> Dict[str, Any]:
    """Extract tools from source files, cluster by normalized unique key, and merge them.
    
    Args:
        tools_dir: Path to the tools directory containing subdirectories with JSON files
        output_dir: Path to the output directory for clustered tools
        folder_domain_map: Dictionary mapping folder names to {domain, subdomain} dictionaries
        csv_files: List of CSV file paths to load
        existing_clustered_tools_dirs: List of paths to existing clustered tools directories
    """
    # Find all JSON files recursively
    json_files = list(tools_dir.rglob('*.json'))
    
    print(f"Found {len(json_files)} source JSON files to process...")

    # Load existing clustered tools, save their foldernames (tool_unique_keys) as a set
    existing_merged_tools = {}
    for existing_clustered_tools_dir in existing_clustered_tools_dirs:
        for subdir in Path(existing_clustered_tools_dir).iterdir():
            if subdir.is_dir():
                for json_file in subdir.rglob('*.json'):
                    with open(json_file, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                    existing_merged_tools[data.get('tool_unique_key', '')] = data

    # Cluster tools by normalized name (extract and cluster in one pass)
    clusters = defaultdict(list)
    tool_count_by_file = {}
    
    for json_file in json_files:
        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            tools = data.get('tools', [])
            metadata = data.get('metadata', {})
            source_file = str(json_file.relative_to(tools_dir))
            
            tool_count_by_file[source_file] = len(tools)
            
            # Extract each tool and cluster by normalized name
            count_existing_tools = 0
            for tool in tools:
                extracted_tool = extract_tool_with_schema(tool, metadata, source_file, folder_domain_map)
                tool_unique_key = extracted_tool.get('tool_unique_key', '')
                if tool_unique_key and tool_unique_key not in existing_merged_tools:
                    clusters[tool_unique_key].append(extracted_tool)
                elif tool_unique_key and tool_unique_key in existing_merged_tools:
                    count_existing_tools += 1
                else:
                    print(f"  Warning: Tool in {source_file} has no tool_unique_key")
            
            print(f"  Processed {len(tools)} tools from {source_file}")
        except Exception as e:
            print(f"  Error processing {json_file}: {e}")
    
    print(f"\nFound {len(clusters)} unique tools (after normalization), {count_existing_tools} existing tools")
    
    # Count duplicates
    duplicates = sum(1 for tools in clusters.values() if len(tools) > 1)
    print(f"  {duplicates} tools have duplicate entries")
    
    # Create output directory
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Clean up old files (delete all tool directories except summary before processing)
    print("Cleaning up old files...")
    import shutil
    try:
        for item in output_dir.iterdir():
            if item.name == '_summary.json':
                continue
            if item.is_dir():
                # Remove tool directories (will be recreated)
                shutil.rmtree(item)
            elif item.is_file() and item.suffix == '.json':
                # Remove any old JSON files directly in output_dir (shouldn't exist, but clean up just in case)
                item.unlink()
    except Exception as e:
        print(f"  Error cleaning up old files: {e}")
    
    # Merge tools
    merged_tools = []
    for normalized_name, tools in clusters.items():
        merged_tool = merge_tools(tools, normalized_name)
        merged_tools.append(merged_tool)
    
    # Load and merge build results from CSV files if csv_files are provided
    unmatched_tools = []  # Tools in merged_tools but not in build_results
    unmatched_build_results = []  # Build results in CSV but not in merged_tools
    if csv_files:
        build_results = load_tool_build_results_csv(csv_files)
        if build_results:
            print(f"\nMerging build results from CSV into tools...")
            matched_count = 0
            matched_keys = set()  # Track which build_results were matched
            
            for tool in merged_tools:
                tool_unique_key = tool.get('tool_unique_key', '')
                if tool_unique_key and tool_unique_key in build_results:
                    build_result = build_results[tool_unique_key]
                    merge_build_results_into_tool(tool, build_result)
                    matched_count += 1
                    matched_keys.add(tool_unique_key)
                else:
                    # Record unmatched tool
                    unmatched_tools.append({
                        'tool_unique_key': tool_unique_key,
                        'tool_name': tool.get('tool_name'),
                        'repo_url': tool.get('repo_url'),
                        'source_file': tool.get('source_file'),
                    })
            
            for tool_unique_key, tool in existing_merged_tools.items():
                if tool_unique_key and tool_unique_key in build_results:
                    build_result = build_results[tool_unique_key]
                    merge_build_results_into_tool(tool, build_result)
                    matched_count += 1
                    matched_keys.add(tool_unique_key)
            
            # Find unmatched build results
            for tool_unique_key, build_result in build_results.items():
                if tool_unique_key not in matched_keys:
                    unmatched_build_results.append({
                        'tool_unique_key': tool_unique_key,
                        'repo_url': build_result.get('repo_url'),
                        'build_result': build_result,
                    })
            
            print(f"  Matched and merged: {matched_count} tools")
            print(f"  Unmatched tools (in original but not in CSV): {len(unmatched_tools)}")
            print(f"  Unmatched build results (in CSV but not in original): {len(unmatched_build_results)}")
            print(f"  Unmatched tools: {[t['repo_url'] for t in unmatched_build_results[0:10]]}")
            
            # Save unmatched data to file
            if unmatched_tools or unmatched_build_results:
                unmatched_output_file = output_dir / '_unmatched_data.json'
                unmatched_data = {
                    'unmatched_tools': unmatched_tools,
                    'unmatched_build_results': unmatched_build_results,
                    'summary': {
                        'unmatched_tools_count': len(unmatched_tools),
                        'unmatched_build_results_count': len(unmatched_build_results),
                        'matched_count': matched_count,
                        'total_tools': len(merged_tools),
                        'total_build_results': len(build_results),
                    }
                }
                with open(unmatched_output_file, 'w', encoding='utf-8') as f:
                    json.dump(unmatched_data, f, indent=2, ensure_ascii=False)
                print(f"  Unmatched data saved to: {unmatched_output_file}")
        else:
            print(f"\n⚠ No build results found in CSV files")
    
    # Save merged tools (with build results if available)
    for merged_tool in merged_tools:
        tool_unique_key = merged_tool.get('tool_unique_key', '')
        if not tool_unique_key:
            continue
        
        # Use normalized_name for filename (already in lowercase + underscore format)
        safe_name = sanitize_filename(tool_unique_key)
        
        # Create folder structure: output_dir/safe_name/safe_name.json
        tool_dir = output_dir / safe_name
        filename = f"{safe_name}.json"
        filepath = tool_dir / filename
        
        # Handle duplicate filenames (shouldn't happen, but just in case)
        counter = 1
        while filepath.exists() and filepath.is_file():
            filename = f"{safe_name}_{counter}.json"
            filepath = tool_dir / filename
            counter += 1
        
        # Create the tool directory (parent of the file)
        tool_dir.mkdir(parents=True, exist_ok=True)

        # Save merged tool
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(merged_tool, f, indent=2, ensure_ascii=False)
    
    for tool_unique_key, tool in existing_merged_tools.items():
        tool_dir = update_dir / tool_unique_key
        filename = f"{tool_unique_key}.json"
        filepath = tool_dir / filename
        # Create the tool directory (parent of the file)
        tool_dir.mkdir(parents=True, exist_ok=True)

        # Save merged tool
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(tool, f, indent=2, ensure_ascii=False)
    
    # Create summary
    summary = {
        'total_unique_tools': len(clusters),
        'total_source_files': len(json_files),
        'total_extracted_tools': sum(tool_count_by_file.values()),
        'tools_with_duplicates': duplicates,
        'tools_by_source_file': tool_count_by_file,
        'output_directory': str(output_dir),
    }
    
    # Save summary
    summary_path = output_dir / '_summary.json'
    with open(summary_path, 'w', encoding='utf-8') as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    
    print(f"\nExtraction and clustering complete!")
    print(f"  Total source files: {len(json_files)}")
    print(f"  Total extracted tools: {sum(tool_count_by_file.values())}")
    print(f"  Unique tools: {len(clusters)}")
    print(f"  Output directory: {output_dir}")
    print(f"  Summary saved to: {summary_path}")
    
    return {
        'merged_tools': merged_tools,
        'summary': summary
    }


def main():
    """Main function."""
    # Load config file
    config = json.load(
        open("article_writer/configs/tool_preprocess.json", "r", encoding="utf-8")
    )
    
    # Set up paths from config (relative to project root where script is run from)
    tools_dir = Path(config.get('tools_dir', 'tools'))
    clustered_tools_dir = Path(config.get('clustered_tools_dir', 'clustered_tools'))
    existing_clustered_tools_dirs = config.get('existing_clustered_tools_dir', [])
    update_build_dir = Path(config.get('update_build_dir', 'update_tools'))
    tool_index_output = Path(config.get('tool_index_structure_file', 'tool_index_structure.json'))
    folder_domain_map_file = Path(config.get('folder_domain_map_file', 'tools_data_test/folder_domain_map.json'))
    extracted_folder_domain_map_file = Path(config.get('extracted_folder_domain_map_file', 'tools_data_test/extracted_folder_domain_map.json'))
    extract_folder_domain_map = config.get('extract_folder_domain_map', True)
    existing_tool_index_structure = Path(config.get('existing_tool_index_structure_file', 'tool_index_structure.json'))
    existing_all_tags = Path(config.get('existing_all_tags_file', 'all_tags.json'))
    
    if not tools_dir.exists():
        print(f"Error: Tools directory not found at {tools_dir.absolute()}")
        print(f"Current working directory: {Path.cwd()}")
        return
    
    # Step 0: Load or extract folder to domain/subdomain mapping
    folder_domain_map = {}
    
    if extract_folder_domain_map:
        # Extract folder to domain/subdomain mapping from tools directory
        print("\nExtracting folder domain mapping from tools directory...")
        folder_domain_map = extract_folder_domain_map_from_tools(tools_dir)
        
        if not folder_domain_map:
            print("  Warning: No folder domain mapping extracted, will fall back to reading domain/subdomain from JSON metadata")
        else:
            # Save extracted mapping to file
            extracted_folder_domain_map_file.parent.mkdir(parents=True, exist_ok=True)
            with open(extracted_folder_domain_map_file, 'w', encoding='utf-8') as f:
                json.dump(folder_domain_map, f, indent=2, ensure_ascii=False)
            print(f"\n✓ Extracted folder domain mapping saved to: {extracted_folder_domain_map_file}")
            return
    else:
        # Load folder to domain/subdomain mapping from existing file
        if folder_domain_map_file.exists():
            print(f"\nLoading folder to domain/subdomain mapping from {folder_domain_map_file}...")
            with open(folder_domain_map_file, 'r', encoding='utf-8') as f:
                folder_domain_map = json.load(f)
            print(f"  Loaded mapping for {len(folder_domain_map)} folders")
        else:
            print(f"\nWarning: Folder domain map file not found at {folder_domain_map_file}")
            print("  Will fall back to reading domain/subdomain from JSON metadata")
    
    # Step 1: Extract and cluster tools, and merge build results from CSV
    csv_files_config = config.get('csv_files', [])
    csv_files = []
    if csv_files_config:
        # Handle both single file (string) and list of files
        if isinstance(csv_files_config, str):
            csv_files = [Path(csv_files_config)]
        elif isinstance(csv_files_config, list):
            csv_files = [Path(f) for f in csv_files_config]
        else:
            print(f"\n⚠ Invalid csv_files config format, expected string or list, got {type(csv_files_config)}")
    
    result = extract_and_cluster_tools(tools_dir, clustered_tools_dir, update_build_dir, folder_domain_map, csv_files, existing_clustered_tools_dirs)
    
    print(f"\n✓ Successfully processed {result['summary']['total_extracted_tools']} tools")
    print(f"✓ Clustered into {result['summary']['total_unique_tools']} unique tools")
    
    # Step 2: Extract tool index structure from merged tools
    structure = extract_tool_index_structure(result['merged_tools'], existing_tool_index_structure, existing_clustered_tools_dirs)
    
    # Save mappings separately for description generation
    mappings_output = Path(config.get('index_tags_mappings_file', tool_index_output.parent / 'index_tags_mappings.json'))
    mappings_data = {
        'domain_to_subdomains': structure.get('domain_to_subdomains', {}),
        'subdomain_to_capabilities': structure.get('subdomain_to_capabilities', {})
    }
    mappings_output.parent.mkdir(parents=True, exist_ok=True)
    with open(mappings_output, 'w', encoding='utf-8') as f:
        json.dump(mappings_data, f, indent=2, ensure_ascii=False)
    print(f"\n✓ Index tags mappings saved to: {mappings_output}")
    
    # Save tool index structure to JSON file (without mappings to keep it clean)
    structure_to_save = {
        'domains': structure.get('domains', []),
        'subdomains': structure.get('subdomains', []),
        'tools': structure.get('tools', [])
    }
    with open(tool_index_output, 'w', encoding='utf-8') as f:
        json.dump(structure_to_save, f, indent=2, ensure_ascii=False)
    
    print(f"\n✓ Tool index structure saved to: {tool_index_output}")
    
    # # Step 3: Collect all tags from merged tools
    all_tags = collect_all_tags(result['merged_tools'], existing_all_tags)
    
    # Save tags to JSON file
    tags_output = Path(config.get('all_tags_file', 'tools_data/all_tags.json'))
    tags_output.parent.mkdir(parents=True, exist_ok=True)
    with open(tags_output, 'w', encoding='utf-8') as f:
        json.dump(all_tags, f, indent=2, ensure_ascii=False)
    
    print(f"\n✓ All tags saved to: {tags_output}")

if __name__ == '__main__':
    main()
