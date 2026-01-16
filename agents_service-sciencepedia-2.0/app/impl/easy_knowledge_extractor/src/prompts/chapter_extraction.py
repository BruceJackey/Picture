import json

def get_chapter_extraction_prompt(toc, batch_num, total_batches, candidate_data):

    toc_info = f"\nDetected Table of Contents:\n{toc}\nPlease prioritize the above TOC structure for chapter/section identification." if toc else "\nNo Table of Contents detected."
        
    batch_info = ""
    if batch_num and total_batches:
        batch_info = f"\nNote: This is batch {batch_num}/{total_batches} of candidates. Please analyze this batch independently."
        
    prompt = f"""Please analyze the following Markdown heading candidates and select the genuine chapter/section headings.
        {toc_info}{batch_info}

        Candidate headings:
        {json.dumps(candidate_data, ensure_ascii=False, indent=2)}

        Requirements:
        1. Select headings with substantive content
        2. Maintain a reasonable hierarchical structure
        3. If TOC information is available, prioritize matching chapters/sections from the TOC and ensure TOC entries are selected
        4. Filter out decorative or navigational headings
        5. If TOC information is incomplete, use it as a structural reference
        6. Target heading levels are 1, 2, and 3
        7. Prefer over-selection to avoid missing important chapters/sections

        Return in JSON format:
        {{
            "selected": [
                {{
                    "candidate_id": 0,
                    "confidence": 0.9,
                    "reason": "Rationale for selection"
                }}
            ]
        }}"""
    return prompt

def get_chapter_extraction_prompt_cn(toc, batch_num, total_batches, candidate_data):

    toc_info = f"\n检测到的目录信息:\n{toc}\n请优先参考上述目录结构进行章节识别。" if toc else "\n未检测到目录信息。"
    
    batch_info = ""
    if batch_num and total_batches:
        batch_info = f"\n注意: 这是第 {batch_num}/{total_batches} 批候选，请独立分析本批内容。"
    
    prompt = f"""请分析以下Markdown标题候选，选择真正的章节标题。
        {toc_info}{batch_info}

        候选标题:
        {json.dumps(candidate_data, ensure_ascii=False, indent=2)}

        要求:
        1. 选择有实质内容的标题
        2. 保持合理的层级结构
        3. 如有目录信息，优先匹配目录中的章节, 确保目录中章节被选中
        4. 过滤掉装饰性、导航性标题
        5. 如有目录信息，但是不完整，注意参考目录结构
        6. 目标章节 level 是1，2，3
        7. 宁可多选不要漏选重要章节

        返回JSON格式:
        {{
            "selected": [
                {{
                    "candidate_id": 0,
                    "confidence": 0.9,
                    "reason": "选择理由"
                }}
            ]
        }}"""
    return prompt