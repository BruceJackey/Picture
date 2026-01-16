"""
基础使用示例：完整的文档处理流程

这个示例展示如何：
1. 初始化LLM客户端
2. 解析PDF文档（或读取Markdown）
3. 切分文档为chunks
4. 提取XML知识和主题
"""

import sys
from pathlib import Path

_p = Path(__file__).resolve()
for _dir in [_p.parent, *_p.parents]:
    if (_dir / "src").exists() and str(_dir) not in sys.path:
        sys.path.insert(0, str(_dir))
        break

import os
import yaml
from pathlib import Path
from typing import List, Dict, Any, Optional

from src import (
    OpenAIClient,
    SimpleChunker,
    LLMChunker,
    XMLExtractor,
    TopicExtractor,
    setup_logger,
    save_to_json
)

def load_config(config_path: str = None) -> Dict[str, Any]:
    """
    加载配置
    
    Args:
        config_path: 配置文件路径，如果为None则使用默认配置
        
    Returns:
        配置字典
    """
    if config_path and os.path.exists(config_path):
        with open(config_path, 'r', encoding='utf-8') as f:
            content = f.read()
        pattern = re.compile(r'\$\{([^}]+)\}')
        content = pattern.sub(lambda m: os.environ.get(m.group(1), m.group(0)), content)
    return yaml.safe_load(content) 


def main():
    # ===== 1. 基础配置 =====
    print("=" * 60)
    print("Doc Knowledge Extractor - Basic Usage Example")
    print("=" * 60)
    
    # 设置日志
    logger = setup_logger('BasicExample', log_file='output/basic_example.log')
    logger.info("开始处理文档")
    
    # 创建输出目录
    os.makedirs('output', exist_ok=True)
    
    # ===== 2. 初始化LLM客户端 =====
    print("\n[1/5] 初始化LLM客户端...")
    
    llm_client = OpenAIClient(
        api_key=os.getenv("OPENAI_API_KEY", "your-api-key"),
        base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
        model_name="gpt-4",
        temperature=0.3
    )
    
    print(f"✓ LLM客户端初始化完成: {llm_client.model_name}")
    
    # ===== 3. 读取文档内容 =====
    print("\n[2/5] 读取文档...")
    
    # 方式1: 如果有PDF，使用PDFParser
    # from doc_knowledge_extractor import PDFParser
    # parser = PDFParser(pdf_client)
    # markdown_content = parser.parse("input.pdf", "output")
    
    # 方式2: 直接读取Markdown文件
    input_file = "input.md"    
    with open(input_file, 'r', encoding='utf-8') as f:
        markdown_content = f.read()
    
    print(f"✓ 文档读取完成，长度: {len(markdown_content)} 字符")
    
    # ===== 4. 文档切片 =====
    print("\n[3/5] 文档切片...")
    
    # 选择切片方式
    use_llm_chunker = True  # 设为False使用简单切片
    
    if use_llm_chunker:
        print("  使用LLM智能切片器...")
        chunker = LLMChunker(llm_client)
        chunks = chunker.chunk(markdown_content)
    else:
        print("  使用简单切片器...")
        chunker = SimpleChunker(chunk_size=1000, overlap=200)
        chunks = chunker.chunk(markdown_content)
    
    print(f"✓ 切片完成，共 {len(chunks)} 个chunks")
    
    # 保存chunks信息
    chunks_data = [chunk.to_dict() for chunk in chunks]
    save_to_json(chunks_data, "output/chunks.json")
    
    # 显示chunks概览
    print("\n  Chunks概览:")
    for i, chunk in enumerate(chunks, 1):
        title = chunk.metadata.get('title', 'N/A')
        length = len(chunk.content)
        print(f"    {i}. {title[:50]:<50} ({length} chars)")
    
    # ===== 5. 知识提取 =====
    print("\n[4/5] 提取结构化知识...")
    
    # XML知识提取
    print("  → 提取XML结构化知识...")
    xml_extractor = XMLExtractor(llm_client, output_dir="output")
    xml_results = xml_extractor.extract(chunks, max_workers=2)
    
    successful_xml = sum(1 for v in xml_results.values() if v)
    print(f"✓ XML提取完成: {successful_xml}/{len(chunks)} 个成功")
    
    # 主题提取
    print("\n  → 提取Wiki主题...")
    topic_extractor = TopicExtractor(llm_client, output_dir="output")
    topic_results = topic_extractor.extract(chunks, max_topics=3)
    
    total_topics = sum(len(topics) for topics in topic_results.values())
    print(f"✓ 主题提取完成: 共生成 {total_topics} 个主题")
    
    # ===== 6. 统计信息 =====
    print("\n[5/5] 处理完成！")
    print("\n" + "=" * 60)
    print("统计信息:")
    print("=" * 60)
    
    usage_stats = llm_client.get_usage_stats()
    print(f"  总Tokens:     {usage_stats['total_tokens']:,}")
    print(f"  提示Tokens:   {usage_stats['prompt_tokens']:,}")
    print(f"  完成Tokens:   {usage_stats['completion_tokens']:,}")
    print(f"\n  Chunks数量:   {len(chunks)}")
    print(f"  XML提取成功:  {successful_xml}")
    print(f"  主题总数:     {total_topics}")
    
    print("\n输出文件:")
    print("  - output/chunks.json              (切片信息)")
    print("  - output/structured_analysis.xml  (合并的XML)")
    print("  - output/all_topics.json          (所有主题)")
    print("  - output/xml_by_chunk/            (按chunk的XML)")
    print("  - output/topics_by_chunk/         (按chunk的主题)")
    print("  - output/basic_example.log        (日志文件)")
    
    logger.info("处理完成")
    print("\n✅ 全部完成！")


if __name__ == "__main__":
    main()