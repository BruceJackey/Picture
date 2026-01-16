def gen_topic_from_chunk_system_prompt(max_topics):
    system_prompt = f"""You are a technical documentation expert skilled at designing independent wiki topics for academic content.

Please design up to {max_topics} independent wiki topics based on the provided chapter content.

Requirements:
1. Each topic should focus on a single concept or method
2. Topics should be relatively independent and understandable when read separately
3. Topic names should be specific and clear, avoiding overly broad descriptions
4. Suitable for creation as independent wiki pages
5. Extracted topics must be in English, with proper nouns aligned with key concepts
6. Content of each topic should be relatively independent; the number of topics can be less than the maximum {max_topics}
7. Skip if the provided chapter content is too brief or consists of preface/introduction-type content
8. Return the topic list directly, one topic per line, in the format:
- Topic 1
- Topic 2

        
    """
    return system_prompt

def gen_topic_from_chunk_user_prompt(max_topics, chunk_info):
    user_prompt = f"""Please design wiki topics for the following content:
Chapter content:
{chunk_info}

Please design {max_topics} independent wiki topics:

Special notes:
1. If the provided chapter content is too brief or consists of preface/introduction-type content lacking substantive information, do not generate topics
2. Only generate topics, do not generate irrelevant content, such as: "Here are 10 independent wiki topics designed based on the provided chapter content"
    """
    return user_prompt

def gen_topic_from_chunk_system_prompt_cn(max_topics):
    system_prompt = f"""你是一位技术文档专家，擅长为学术内容设计独立的wiki主题。

        请基于提供的章节内容，设计最多 {max_topics} 个独立的wiki主题。

        要求：
        1. 每个主题应该聚焦单一概念或方法
        2. 主题之间相对独立，可以单独阅读理解
        3. 主题名称要具体明确，避免过于宽泛
        4. 适合制作成独立的wiki页面
        5. 提取的主题应该尽量以英语为主，专有命题尽量和知识点对齐
        6. 各主题的内容要相对独立，主题数可以少于最大值 {max_topics}
        7. 如果提供的章节内容过于简短或者是前言, 简介类内容则略过
        8. 直接返回主题列表，每行一个主题，格式如：
        - 主题1
        - 主题2

        
    """
    return system_prompt

def gen_topic_from_chunk_user_prompt_cn(max_topics, chunk_info):
    user_prompt = f"""请为以下内容设计wiki主题：
        章节内容：
        {chunk_info}

        请设计{max_topics}个独立的wiki主题：

        特别注意：
        1. 如果提供的章节内容过于简短或者是前言, 简介类内容缺少实质性内容则不生成主题
        2. 只生成主题, 不要生成无关内容，例如：1. 以下是基于所提供章节内容设计的10个独立的wiki主题 
    """
    return user_prompt