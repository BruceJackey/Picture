import json

def get_toc_extraction_prompt(candidate_toc, first_lines, toc_cut = 3000):
    if candidate_toc:
        prompt = f"""Please extract the complete Table of Contents (TOC) from the following document content.

            A candidate TOC has been extracted using rule-based methods, but it may be inaccurate (potentially including non-TOC content or missing portions of the actual TOC).
            Based on the complete document content provided, please extract the correct and complete Table of Contents.

            Requirements:
            1. **Return only the original text of the TOC section**, preserving the original formatting (indentation, page numbers, numbering schemes, etc.)
            2. Exclude non-TOC content such as copyright notices, ISBN, licenses, prefaces, etc.
            3. The TOC should include chapter/section titles and their corresponding page numbers or identifiers
            4. If the document genuinely contains no TOC, return: NO_TOC_FOUND

            Candidate TOC (for reference only):
            ---
            {candidate_toc[:toc_cut]}
            ---

            First 1000 lines of the complete document:
            ---
            {first_lines}
            ---

            Please extract the correct and complete Table of Contents:"""
    else:
        prompt = f"""Please extract the complete Table of Contents (TOC) from the following document content.

            Requirements:
            1. **Return only the original text of the TOC section**, preserving the original formatting (indentation, page numbers, numbering schemes, etc.)
            2. Exclude non-TOC content such as copyright notices, ISBN, licenses, prefaces, etc.
            3. The TOC should include chapter/section titles and their corresponding page numbers or identifiers
            4. The TOC typically begins with headings such as "目录", "CONTENTS", "Table of Contents", etc.
            5. If the document genuinely contains no TOC, return: NO_TOC_FOUND

            First 1000 lines of the document:
            ---
            {first_lines}
            ---

            Please extract the complete Table of Contents:"""
    return prompt

def get_toc_extraction_prompt_cn(candidate_toc, first_lines, toc_cut = 3000):
    if candidate_toc:
        prompt = f"""请从以下文档内容中提取完整的目录（Table of Contents）。

            我已经用规则提取了一个候选目录，但可能不准确（可能包含了非目录内容，或者遗漏了部分目录）。
            请你根据完整的文档内容，提取出正确完整的目录。

            要求：
            1. **只返回目录部分的原始文本**，保持原格式（缩进、页码、编号等）
            2. 不要包含版权信息、ISBN、许可证、前言等非目录内容
            3. 目录应该包含章节标题和页码/编号
            4. 如果文档中确实没有目录，返回：NO_TOC_FOUND

            候选目录（仅供参考）：
            ---
            {candidate_toc[:toc_cut]}
            ---

            完整文档前1000行：
            ---
            {first_lines}
            ---

            请提取正确的完整目录："""
    else:
        prompt = f"""请从以下文档内容中提取完整的目录（Table of Contents）。

            要求：
            1. **只返回目录部分的原始文本**，保持原格式（缩进、页码、编号等）
            2. 不要包含版权信息、ISBN、许可证、前言等非目录内容
            3. 目录应该包含章节标题和页码/编号
            4. 目录通常以"目录"、"CONTENTS"、"Table of Contents"等标题开始
            5. 如果文档中确实没有目录，返回：NO_TOC_FOUND

            文档前1000行：
            ---
            {first_lines}
            ---

            请提取完整目录："""
    return prompt