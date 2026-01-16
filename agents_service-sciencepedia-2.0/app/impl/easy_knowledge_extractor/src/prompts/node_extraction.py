from typing import List, Dict, Any
from collections import defaultdict
from ..utils.data_structure import DocumentChunk
from ..utils.text_utils import truncate_by_words

def gen_global_content_type_system():  
    content_type = """You are a content classification expert. Please determine the most suitable content type for this book.  

    **Available Types**:  
    1. math_physics - Mathematics and Physics (theorems, formulas, rigorous derivations)  
    2. engineering - Engineering and Technology (system design, technical implementation)  
    3. theory - Theoretical Research (conceptual frameworks, theoretical analysis)  
    4. practical - Practical Operations (tutorials, cases, procedures)  

    **Criteria**:  
    - Nature of main content (mathematical derivation vs technical implementation vs theoretical analysis vs practical operations)  
    - Writing style and expression  
    - Typical keywords and terminology  

    **Output Format**:  
    Output only one type, nothing else: math_physics or engineering or theory or practical"""  
    return content_type 

def gen_global_content_type_user(snippet, sample, truncated_flag):
    content_type = f"""Please determine the content type of this book:

    {snippet}

    {f'[Truncated, the above is partial content from the first {len(sample)} chapters]' if truncated_flag else '[The above is content from the first few chapters]'}

    Output one type: math_physics or engineering or theory or practical"""
    return content_type

def _format_nodes_summary(nodes: List[Dict]) -> str:
    """Format node summary (for Round 5)"""
    if not nodes:
        return "No nodes identified yet."
    
    summary = f"Total {len(nodes)} nodes:\n\n"
    type_groups = defaultdict(list)
    for node in nodes:
        node_type = node.get('node_type', 'Unknown')
        type_groups[node_type].append(node)
    
    for node_type in sorted(type_groups.keys()):
        node_list = type_groups[node_type]
        summary += f"【{node_type}】({len(node_list)} nodes):\n"
        for i, node in enumerate(node_list[:10], 1):
            name = node.get('name', 'N/A')
            summary += f"  {i}. {name}\n"
        if len(node_list) > 10:
            summary += f"  ... and {len(node_list) - 10} more\n"
        summary += "\n"
    
    return summary


def _build_round_prompt_for_node_extraction(round_config: Dict, 
                        previous_nodes: List[Dict], strategy) -> str:
    """Build system prompt for extraction round"""
    round_num = round_config['round']
    round_name = round_config['name']
    focus = round_config['focus']
    description = round_config['description']
    
    node_types_str = ", ".join(strategy['node_types'])
    
    # General quality standards
    quality_standards = """
**Node Extraction Quality Standards**:
1. **Strictly based on source text** - No fabrication, extract only entities explicitly present in the text
2. **Self-contained** - Node names should be complete and clear, avoid vague references (e.g., "this theorem", "the method")
3. **Evidence support** - Each node must provide an evidence snippet from the source text
4. **Type accuracy** - Choose the correct node type
5. **Avoid duplication** - Check for duplicates with already extracted nodes
6. **Confidence** - Lower confidence (0.0-1.0) when uncertain
"""
    
    if round_num <= 4:
        # Rounds 1-4: Normal node extraction
        system_prompt = f"""You are a knowledge graph construction expert ({strategy['name']}).

**Task**: Round {round_num} Node Extraction - {round_name}

{quality_standards}

**Round Objective**: {description}
**Round Focus**: {focus}

**Node Types** (must choose from): {node_types_str}

**Output Format** (strict JSON array):
[
{{
"id": "node:entity-name",
"name": "Complete entity name (self-contained, no vague references)",
"node_type": "Node type",
"description": "Brief description (1-2 sentences, based on source text)",
"aliases": ["alias1", "alias2"],
"latex": "LaTeX formula (if any, without $ symbols)",
"assumptions": "Assumptions (for Statement type when present in text)",
"conclusions": "Conclusions (for Statement type when present in text)",
"evidence": "Supporting text snippet (50-200 words)",
"confidence": 0.85
}}
]

**Important Notes**:
- This round focuses on {focus}, don't be greedy
- Name must be complete (e.g., "Schrodinger equation" not just "equation")
- Description based on source text, can be summarized but not fabricated
- Evidence must be direct quote from source text
- Use lowercase English and hyphens for id, e.g., "node:schrodinger-equation"
- Avoid duplication with already extracted nodes
- Return empty array [] if no relevant content in source text
"""
    else:
        # Round 5: Normalization operations
        nodes_summary = _format_nodes_summary(previous_nodes)
        system_prompt = f"""You are a knowledge graph quality optimization expert.

**Task**: Round 5 - Attribute Refinement and Normalization

{quality_standards}

**Extracted Nodes** (from Rounds 1-4, total {len(previous_nodes)} nodes):
{nodes_summary}

**Available Operations in This Round**:

1. **Add Missing Node**
{{
"action": "add_node",
"id": "node:new-entity",
"name": "Entity name",
"node_type": "Type",
"description": "Description",
"evidence": "Source text snippet",
"confidence": 0.75,
"supplement_reason": "Explain why this was missed in Rounds 1-4"
}}

2. **Update Node Attributes** (supplement assumptions/conclusions/latex for Statement nodes)
{{
"action": "update_attributes",
"node_id": "node:existing-id",
"updates": {{
"latex": "Complete formula",
"assumptions": "Assumptions",
"conclusions": "Conclusions"
}},
"evidence": "Source text basis"
}}

3. **Merge Duplicate Nodes**
{{
"action": "merge_nodes",
"canonical_id": "node:keep-id",
"canonical_name": "Standard name to keep",
"merge_ids": ["node:dup-id-1", "node:dup-id-2"],
"reason": "Explain why these nodes are duplicates",
"evidence": "Source text basis"
}}

4. **Disambiguation Notes**
{{
"action": "disambiguation",
"node_ids": ["node:id-1", "node:id-2"],
"disambiguation_notes": {{
"node:id-1": "Distinction note 1",
"node:id-2": "Distinction note 2"
}},
"reason": "Why disambiguation is needed"
}}

**Output Format** (JSON array containing various operations):
[
{{"action": "add_node", ...}},
{{"action": "update_attributes", ...}},
{{"action": "merge_nodes", ...}}
]

**Important Notes**:
- Return empty array [] if Rounds 1-4 were already complete and well-normalized
- Be very cautious when adding nodes, must be obvious omissions
- All operations must be based on source text evidence
- Prioritize attribute supplements for Statement type nodes
"""
    
    return system_prompt
    
def _build_user_prompt_for_node_extraction(chunk: DocumentChunk, 
                        round_config: Dict) -> str:
    """Build user prompt"""
    chunk_title = chunk.metadata.get('title', 'Unknown')
    
    # Truncate content
    snippet, truncated = truncate_by_words(chunk.content, max_words=30000)
    
    chunk_info = f"""**Chapter Title**: {chunk_title}

**Complete Chapter Content**:
{'='*60}
{snippet}
{'='*60}
{'[Content truncated, please use only the visible content above]' if truncated else '[The above is the complete content]'}
"""
    
    round_num = round_config['round']
    round_name = round_config['name']
    
    user_prompt = f"""Please extract knowledge graph nodes from the following content (Round {round_num}: {round_name}):

{chunk_info}

**Task for This Round**: {round_config['description']}

**Quality Requirements**:
- Strictly based on source text, no fabrication
- Entity names should be self-contained and complete
- Must provide evidence (source text snippet)
- Lower confidence when uncertain
- Output valid JSON format
- Unified chunk_id: {chunk.id}
- Avoid duplication and vague references

Please output strictly in the JSON format specified in the system prompt. Return [] if nothing needs to be extracted."""
    
    return user_prompt