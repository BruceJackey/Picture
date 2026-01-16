from mpxpy.mathpix_client import MathpixClient
import os
from tqdm import tqdm

import re
import time
import json
import hashlib
from datetime import datetime
from typing import List, Dict, Any, Tuple, Optional
from dataclasses import dataclass, field
from abc import ABC, abstractmethod
from concurrent.futures import ThreadPoolExecutor, as_completed
import logging
import threading

from prompt_textbook import get_toc_from_file, get_chapter_chunk
from prompt_textbook import create_focused_system_prompt_for_wiki, create_focused_user_prompt_for_wiki
from prompt_textbook import gen_topic_from_chunk_system_prompt, gen_topic_from_chunk_user_prompt
from prompt_textbook import gen_xml_note_from_chunk_system_prompt, gen_xml_note_from_chunk_user_prompt

import asyncio
import litellm
from abc import ABC, abstractmethod


@dataclass
class DocumentChunk:
    """文档片段数据结构"""
    id: str
    content: str
    start_pos: int
    end_pos: int
    metadata: Dict[str, Any] = field(default_factory=dict)

@dataclass
class HierarchicalSection:
    """分层章节结构"""
    html_section: Dict[str, Any]
    md_section: Optional[Dict[str, Any]] = None
    children: List['HierarchicalSection'] = field(default_factory=list)
    parent: Optional['HierarchicalSection'] = None
    match_confidence: float = 0.0
    search_range: Dict[str, int] = field(default_factory=dict)
    markdown_content: str = ""
    section_boundaries: Dict[str, int] = field(default_factory=dict)

@dataclass
class KnowledgePoint:
    """知识点数据结构"""
    id: str
    title: str
    content: str
    category: str
    importance: float
    chunk_id: str
    formulas: List[str] = field(default_factory=list)
    difficulty_level: str = "中等"
    meta_info: str = ""


@dataclass
class TokenUsage:
    """Token使用统计"""
    total_tokens: int = 0
    completion_tokens: int = 0
    prompt_tokens: int = 0
    
    def add(self, usage_dict: dict):
        """累加token使用量"""
        self.total_tokens += usage_dict.get('total_tokens', 0)
        self.completion_tokens += usage_dict.get('completion_tokens', 0)
        self.prompt_tokens += usage_dict.get('prompt_tokens', 0)


class LLMClient(ABC):
    """LLM客户端抽象类"""
    
    def __init__(self, model_name: str = "gpt-4"):
        self.model_name = model_name
        self.logger = logging.getLogger(self.__class__.__name__)
        self._usage = TokenUsage()
        self._lock = asyncio.Lock()  # 异步锁

    @abstractmethod
    def chat_completion(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """发送聊天完成请求"""
        raise NotImplementedError("子类必须实现此方法")

    @abstractmethod
    async def chat_acompletion(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """异步发送聊天完成请求"""
        raise NotImplementedError("子类必须实现此方法")
    
    @property
    def total_tokens(self) -> int:
        return self._usage.total_tokens
    
    @property
    def completion_tokens(self) -> int:
        return self._usage.completion_tokens
    
    @property
    def prompt_tokens(self) -> int:
        return self._usage.prompt_tokens
    
    def get_usage_stats(self) -> dict:
        """获取使用统计"""
        return {
            "total_tokens": self.total_tokens,
            "completion_tokens": self.completion_tokens,
            "prompt_tokens": self.prompt_tokens
        }


class LiteLLMClient(LLMClient):
    """基于 LiteLLM 的异步客户端 - 支持多种模型"""
    
    def __init__(
        self, 
        model_name: str = "litellm_proxy/gemini-2.5-flash",
        temperature: float = 0.6,
        max_tokens: int = 4000,
        timeout: int = 360,
        **kwargs
    ):
        """
        初始化 LiteLLM 客户端
        
        Args:
            model_name: 模型名称，如 "gpt-4", "azure/gpt-4", "gemini/gemini-pro" 等
            api_key: API密钥（可选，也可通过环境变量设置）
            base_url: API基础URL（用于代理或自定义端点）
            api_version: API版本（Azure需要）
            temperature: 温度参数
            max_tokens: 最大token数
            timeout: 请求超时时间（秒）
            **kwargs: 其他LiteLLM参数
        """
        super().__init__(model_name)
        
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout
        
        # 存储额外参数（如 Azure 需要的配置）
        self.extra_params = kwargs

        self.logger.info(f"LiteLLM客户端初始化完成 - 模型: {model_name}")

    def chat_completion(
            self, 
            messages: List[Dict[str, str]], 
            **kwargs
        ) -> str:
            """
            异步聊天完成请求
            
            Args:
                messages: 消息列表
                temperature: 覆盖默认温度
                max_tokens: 覆盖默认最大token数
                **kwargs: 其他参数传递给 LiteLLM
                
            Returns:
                str: AI回复内容
            """
            try:
                # 合并参数
                params = {
                    "model": self.model_name,
                    "messages": messages,
                    # "temperature": temperature if temperature is not None else self.temperature,
                    # "max_tokens": max_tokens if max_tokens is not None else self.max_tokens,
                    # "timeout": self.timeout,
                    # **self.extra_params,
                    # **kwargs
                }
                
                # 异步调用 LiteLLM
                response = litellm.completion(**params)
                
                # 提取内容
                if not response or not response.choices:
                    raise Exception("LiteLLM API返回格式错误: 没有choices")
                
                content = response.choices[0].message.content
                
                # 异步更新token统计
                if hasattr(response, 'usage') and response.usage:
                    usage_dict = response.usage.model_dump() if hasattr(response.usage, 'model_dump') else response.usage
                    self._usage.add(usage_dict) 
                    self.logger.debug(f"Token使用: {usage_dict}")
                
                # 确保返回字符串
                if content is None:
                    self.logger.warning("API返回的content为None")
                    return ""
                
                return str(content).strip()
                
            except litellm.exceptions.Timeout as e:
                self.logger.error(f"请求超时: {e}")
                raise
            except litellm.exceptions.APIError as e:
                self.logger.error(f"API错误: {e}")
                raise
            except Exception as e:
                self.logger.error(f"请求失败: {type(e).__name__}: {e}")
                raise

    async def chat_acompletion(
        self, 
        messages: List[Dict[str, str]], 
        **kwargs
    ) -> str:
        """
        异步聊天完成请求
        
        Args:
            messages: 消息列表
            temperature: 覆盖默认温度
            max_tokens: 覆盖默认最大token数
            **kwargs: 其他参数传递给 LiteLLM
            
        Returns:
            str: AI回复内容
        """
        try:
            # 合并参数
            params = {
                "model": self.model_name,
                "messages": messages,
                # "temperature": temperature if temperature is not None else self.temperature,
                # "max_tokens": max_tokens if max_tokens is not None else self.max_tokens,
                "timeout": self.timeout,
                # **self.extra_params,
                # **kwargs
            }
            
            # 异步调用 LiteLLM
            response = await litellm.acompletion(**params)
            
            # 提取内容
            if not response or not response.choices:
                raise Exception("LiteLLM API返回格式错误: 没有choices")
            
            content = response.choices[0].message.content
            
            # 异步更新token统计
            if hasattr(response, 'usage') and response.usage:
                async with self._lock:
                    usage_dict = response.usage.model_dump() if hasattr(response.usage, 'model_dump') else response.usage
                    self._usage.add(usage_dict)
                    
                self.logger.debug(f"Token使用: {usage_dict}")
            
            # 确保返回字符串
            if content is None:
                self.logger.warning("API返回的content为None")
                return ""
            
            return str(content).strip()
            
        except litellm.exceptions.Timeout as e:
            self.logger.error(f"请求超时: {e}")
            raise
        except litellm.exceptions.APIError as e:
            self.logger.error(f"API错误: {e}")
            raise
        except Exception as e:
            self.logger.error(f"请求失败: {type(e).__name__}: {e}")
            raise
    
    async def batch_completion(
        self, 
        batch_messages: List[List[Dict[str, str]]], 
        **kwargs
    ) -> List[str]:
        """
        批量异步请求（并发执行）
        
        Args:
            batch_messages: 多个消息列表
            **kwargs: 传递给 chat_acompletion 的参数
            
        Returns:
            List[str]: 多个AI回复
        """
        tasks = [self.chat_acompletion(msgs, **kwargs) for msgs in batch_messages]
        return await asyncio.gather(*tasks, return_exceptions=True)

class LLMClient:
    """LLM客户端抽象类"""
    
    def __init__(self, model_name: str = "gpt-4"):
        self.model_name = model_name
        self.logger = logging.getLogger("LLMClient")
    
    def chat_completion(self, messages: List[Dict[str, str]], temperature: float = 0.7) -> str:
        """发送聊天完成请求"""
        raise NotImplementedError("子类必须实现此方法")

class OpenAIClient(LLMClient):
    """OpenAI客户端 - 线程安全版本"""
    
    def __init__(self, api_key: str, model_name: str = "gpt-4", base_url: str = ""):
        from openai import AzureOpenAI

        super().__init__(model_name)
        self.api_key = api_key
        self.base_url = base_url
        self.api_version = "2024-12-01-preview"
        self.model = model_name or "o3-mini"
        self.client = AzureOpenAI(
            api_key=self.api_key,
            api_version=self.api_version,
            azure_endpoint=self.base_url
        )
        self.max_tokens = 4000
        self.temperature = 0
        
        # 线程安全的计数器
        self._lock = threading.Lock()
        self._total_tokens = 0
        self._completion_tokens = 0
        self._prompt_tokens = 0

    @property
    def total_tokens(self):
        with self._lock:
            return self._total_tokens

    @property 
    def completion_tokens(self):
        with self._lock:
            return self._completion_tokens

    @property
    def prompt_tokens(self):
        with self._lock:
            return self._prompt_tokens

    def chat_completion(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """OpenAI API调用 - 线程安全版本"""
        try:
            result = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                # temperature=kwargs.get("temperature", self.temperature),
                # max_tokens=kwargs.get("max_tokens", self.max_tokens)
            )
            
            # 提取回复内容
            if not result or not result.choices:
                raise Exception("OpenAI API返回格式错误: 没有choices")
                
            content = result.choices[0].message.content
            
            # 线程安全地更新token计数
            if result.usage:
                usage = result.usage.to_dict()
                with self._lock:
                    self._total_tokens += usage.get('total_tokens', 0)
                    self._completion_tokens += usage.get('completion_tokens', 0)
                    self._prompt_tokens += usage.get('prompt_tokens', 0)
            
            # 确保返回字符串类型
            if content is None:
                self.logger.warning("API返回的content为None")
                return ""
            
            return str(content).strip()

        except Exception as e:
            self.logger.error(f"API请求失败: {e}")
            raise
        
def truncate_by_whitespace_words(text: str, max_words: int = 30000):
    words = text.split()
    if len(words) <= max_words:
        return text, False
    snippet = " ".join(words[:max_words])
    return snippet, True

def parse_pdf(file_path, output_path, client, file_name = None):
    # Process a PDF with multiple output formats
    pdf = client.pdf_new(
        file_path=file_path,
        convert_to_md=True,
        convert_to_docx=True,
        convert_to_html = True
    )

    # Wait for processing to complete. Optional timeout argument is 60 seconds by default.
    pdf.wait_until_complete(timeout=2000)

    if not file_name:
        # 使用 os.path.basename 跨平台获取文件名
        base_name = os.path.basename(file_path)
        # 或者更安全的方式：
        file_name = os.path.splitext(base_name)[0] + '.md'
    
    md_output_path = os.path.join(output_path, file_name) 
    md_text = pdf.to_md_text()  # is type str
    md_out_path = pdf.to_md_file(path=md_output_path)
    return md_text



class BaseAgent(ABC):
    """基础Agent抽象类"""
    
    def __init__(self, name: str):
        self.name = name
        self.logger = logging.getLogger(f"Agent.{name}")
    
    @abstractmethod
    def process(self, input_data: Any) -> Any:
        """处理数据的抽象方法"""
        pass
    
    def log(self, message: str, level: str = "info"):
        """统一的日志记录"""
        getattr(self.logger, level)(f"[{self.name}] {message}")

class DocumentChunkerAgent(BaseAgent):
    """简化版文档切片Agent"""
    
    def __init__(self, chunk_size: int = 3000, overlap: int = 300):
        super().__init__("DocumentChunker")
        self.chunk_size = chunk_size
        self.overlap = overlap
    
    def process(self, markdown_content: str) -> List[DocumentChunk]:
        """将文档按大小切分成片段"""
        self.log(f"开始切片文档，长度: {len(markdown_content)}")
        
        chunks = []
        text = markdown_content.strip()
        
        start_pos = 0
        chunk_index = 0
        
        while start_pos < len(text):
            # 计算当前chunk的结束位置
            end_pos = min(start_pos + self.chunk_size, len(text))
            
            # 如果不是最后一个chunk，尝试在合适的位置切分
            if end_pos < len(text):
                # 优先在段落边界切分（双换行）
                last_paragraph_break = text.rfind('\n\n', start_pos, end_pos)
                if last_paragraph_break != -1 and last_paragraph_break > start_pos + self.chunk_size * 0.7:
                    end_pos = last_paragraph_break + 2
                else:
                    # 其次在句号后切分
                    last_sentence_end = text.rfind('。', start_pos, end_pos)
                    if last_sentence_end == -1:
                        last_sentence_end = text.rfind('.', start_pos, end_pos)
                    
                    if last_sentence_end != -1 and last_sentence_end > start_pos + self.chunk_size * 0.7:
                        end_pos = last_sentence_end + 1
                    else:
                        # 最后在单换行处切分
                        last_line_break = text.rfind('\n', start_pos, end_pos)
                        if last_line_break != -1 and last_line_break > start_pos + self.chunk_size * 0.7:
                            end_pos = last_line_break + 1
            
            # 提取chunk内容
            chunk_content = text[start_pos:end_pos].strip()
            
            if chunk_content:  # 确保chunk不为空
                chunk_id = hashlib.md5(f"{chunk_index}_{chunk_content[:100]}".encode()).hexdigest()[:12]
                
                chunk = DocumentChunk(
                    id=chunk_id,
                    content=chunk_content,
                    start_pos=start_pos,
                    end_pos=end_pos,
                    metadata={
                        "chunk_index": chunk_index,
                        "char_count": len(chunk_content),
                        "is_last": end_pos >= len(text)
                    }
                )
                
                chunks.append(chunk)
                chunk_index += 1
            
            # 计算下一个chunk的开始位置（考虑overlap）
            next_start = end_pos - self.overlap
            
            # 确保overlap不会导致重复太多或者向后移动
            if next_start <= start_pos:
                next_start = start_pos + max(1, self.chunk_size // 2)
            
            start_pos = next_start
            
            # 如果已经到达文档末尾，跳出循环
            if end_pos >= len(text):
                break
        
        self.log(f"文档切片完成，共生成 {len(chunks)} 个片段")
        return chunks

class LLMDocChapterExtractor(BaseAgent):
    """基于LLM的章节提取器 - 基础版"""
    
    def __init__(self, llm_client):
        super().__init__("DocumenLLMDocChapterExtractortChunker")
        self.llm_client = llm_client
    
    def process(self, markdown_content: str) -> List[Dict]:
        chapters = self.extract_chapters(markdown_content)
        chunks = self.to_chunks(chapters)
        self.log(f"文档切片完成，共生成 {len(chunks)} 个片段")
        return chunks

    def extract_chapters(self, markdown_content: str, table_of_contents: str = None) -> List[Dict]:
        """提取章节"""
        # 0. 如果没有提供目录，尝试自动提取
        if not table_of_contents:
            table_of_contents = self._extract_table_of_contents(markdown_content)
        
        # 1. 提取候选标题
        candidates = self._extract_candidates(markdown_content)
        # 2. LLM分析
        selected = self._llm_analyze(candidates, table_of_contents)
        # 3. 计算内容范围
        chapters = self._calculate_ranges(selected, candidates, markdown_content)
        
        return chapters

    def _extract_table_of_contents(self, content: str) -> Optional[str]:
        """
        提取文档目录 - 规则提取候选 + LLM确认方案
        
        流程：
        1. 用规则提取一个候选目录（可能不准确）
        2. 将候选目录 + 前1000行数据一起发给LLM
        3. LLM返回正确的目录，或返回空
        
        Args:
            content: 文档内容
        
        Returns:
            提取的目录文本，如果没有目录返回None
        """
        lines = content.split('\n')
        
        # 第一步：规则提取候选目录
        candidate_toc = self._extract_toc_candidate(content)
        # 第二步：准备前1000行数据
        first_1000_lines = '\n'.join(lines[:1000])

        # 限制总字符数（避免超token）
        max_chars = 30000  # 约5000 tokens
        if len(first_1000_lines) > max_chars:
            first_1000_lines = first_1000_lines[:max_chars]

        # 第三步：调用LLM提取真正的目录
        toc = self._extract_toc_by_llm(first_1000_lines, candidate_toc)
        return toc


    def _extract_toc_candidate(self, content: str) -> Optional[str]:
        """
        用规则快速提取一个候选目录（不求准确，只求找到大概位置）
        
        Args:
            content: 文档内容
        
        Returns:
            候选目录文本，如果完全找不到返回None
        """
        lines = content.split('\n')
        
        # 目录标识词
        toc_indicators = [
            r'目\s*录',
            r'Table\s+of\s+Contents?',
            r'CONTENTS?',
            r'TOC',
            r'索\s*引',
        ]
        
        toc_start = -1
        
        # 寻找目录开始位置
        for i, line in enumerate(lines[:500]):  # 只在前500行找
            line_clean = line.strip()
            if not line_clean:
                continue
            
            for pattern in toc_indicators:
                if re.search(pattern, line_clean, re.IGNORECASE):
                    toc_start = i
                    break
            
            if toc_start >= 0:
                break
        
        if toc_start < 0:
            return None
        
        # 从找到的位置开始，提取接下来的内容作为候选
        # 不做复杂判断，取固定行数
        toc_end = min(toc_start + 300, len(lines))
        
        candidate = '\n'.join(lines[toc_start:toc_end])
        
        return candidate.strip() if candidate.strip() else None


    def _extract_toc_by_llm(self, first_1000_lines: str, candidate_toc: Optional[str]) -> Optional[str]:
        """
        使用LLM提取真正的目录
        
        Args:
            first_1000_lines: 文档前1000行
            candidate_toc: 规则提取的候选目录（可能为None）
        
        Returns:
            提取的目录文本，如果没有目录返回None
        """
        
        # 构建提示词
        prompt = get_toc_from_file(candidate_toc, first_1000_lines)

        try:
            response = self.llm_client.chat_completion(messages=[{"role": "user", "content": prompt}],) 
            # 处理响应
            if not response:
                return None
            
            response = response.strip()
            
            # 检查是否没有找到目录
            if "NO_TOC_FOUND" in response:
                print("✗ LLM未找到目录")
                return None
            
            # 基本验证：目录应该有多行
            lines = [l for l in response.split('\n') if l.strip()]
            if len(lines) < 3:
                print("✗ 提取的内容太短，可能不是目录")
                return None
            
            return response
            
        except Exception as e:
            print(f"✗ LLM调用失败: {e}")
            return None

    def _extract_candidates(self, content: str) -> List[Dict]:
        """提取标题候选（改进版）"""
        candidates = []
        lines = content.split('\n')
        pos = 0
        
        for i, line in enumerate(lines):
            line_start = pos
            pos += len(line) + 1
            
            if match := re.match(r'^(#{1,6})\s+(.+)', line.strip()):
                level = len(match.group(1))
                title = match.group(2).strip()
                
                # 提取上下文
                context_start = max(0, line_start - 200)
                context_end = min(len(content), pos + 200)
                after_context = content[pos:context_end].strip()
                
                candidate = {
                    'id': len(candidates),
                    'level': level,
                    'title': title,
                    'line_num': i,
                    'start_pos': line_start,
                    'end_pos': pos - 1,
                    'after_context': after_context[:51],
                    'has_content': len(after_context.strip()) > 50,
                    'is_numbered': bool(re.match(r'^\d+\.', title)),  # 新增
                    'is_toc_header': any(kw in title.lower() 
                                        for kw in ['contents', 'outline', 'index'])  # 新增
                }
                
                candidates.append(candidate)
        
        # 1. 合并"主标题+副标题"（同级）
        merged = self._merge_consecutive_titles(candidates, content)
        
        # 2. 处理"空父节点+子节点"（跨级）
        merged = self._merge_empty_parent_sections(merged, content)
        
        # 过滤掉没有实质内容的候选
        merged = self._filter_empty_candidates(merged, content)
        
        return merged

    def _filter_empty_candidates(self, candidates: List[Dict], content: str) -> List[Dict]:
        """过滤掉没有实质内容的候选"""
        filtered = []
        
        for i, candidate in enumerate(candidates):
            # 计算内容范围
            start = candidate['end_pos']
            
            # 找到内容结束位置
            if i + 1 < len(candidates):
                end = candidates[i + 1]['start_pos']
            else:
                end = len(content)
            
            # 提取内容
            section_content = content[start:end].strip()
            
            # ✅ 只保留有实质内容的候选（超过50字符）
            if len(section_content) >= 50:
                filtered.append(candidate)
            else:
                # 可选：记录被过滤的标题
                pass        
        # 重新编号
        for idx, candidate in enumerate(filtered):
            candidate['id'] = idx
        
        return filtered

    def _merge_consecutive_titles(self, candidates: List[Dict], content: str) -> List[Dict]:
        """合并连续的标题（支持多个连续标题）"""
        merged = []
        i = 0
        
        while i < len(candidates):
            current = candidates[i]
            titles_to_merge = [current['title']]
            last_idx = i
            
            # ✅ 改进：循环检查后续所有可合并的标题
            j = i + 1
            while j < len(candidates):
                next_title = candidates[j]
                
                # 使用原有的判断逻辑
                if self._should_merge_titles(candidates[last_idx], next_title, content):
                    titles_to_merge.append(next_title['title'])
                    last_idx = j
                    j += 1
                else:
                    break  # 不能合并，停止
            
            # 如果收集到多个标题，合并它们
            if len(titles_to_merge) > 1:
                current['title'] = ': '.join(titles_to_merge)
                current['end_pos'] = candidates[last_idx]['end_pos']
                current['after_context'] = candidates[last_idx]['after_context']
                current['has_content'] = candidates[last_idx]['has_content']
            
            merged.append(current)
            i = last_idx + 1
        
        # 重新编号
        for idx, candidate in enumerate(merged):
            candidate['id'] = idx
        
        return merged


    def _should_merge_titles(self, current: Dict, next_title: Dict, content: str) -> bool:
        """判断是否应该合并连续标题（你的版本）"""
        
        # 1. current级别必须 >= next（同级或父→子都可以尝试合并）
        if current['level'] < next_title['level']:
            return False
        
        # 2. 如果当前标题是"目录类"，不合并
        toc_keywords = ['contents', 'table of contents', 'outline', 'index', '目录']
        if any(kw in current['title'].lower() for kw in toc_keywords):
            return False
        
        # 3. 检查两个标题之间的内容
        between_content = content[current['end_pos']:next_title['start_pos']].strip()
        
        # 如果中间几乎没有内容（少于100字符），可能需要合并
        if len(between_content) < 100:  # ← 建议改为100
            # 检查第二个标题后面是否有实质内容
            if next_title['has_content']:
                return True  # 合并
        
        # 4. 检查是否是编号列表模式
        if re.match(r'^\d+\.', next_title['title']):
            return False
        
        return False

    def _merge_empty_parent_sections(self, candidates: List[Dict], content: str) -> List[Dict]:
        """
        处理"空章节+实质子节"的情况
        
        示例：
        ## 第一章       <- 内容很少
        ### 1.1 第一节  <- 有实质内容
        
        处理结果：
        - 将"第一章"的简短内容合并到 1.1
        - 1.1 的 metadata 记录 parent_title = "第一章"
        """
        merged = []
        i = 0
        
        while i < len(candidates):
            current = candidates[i]
            
            # 检查是否是"空父节点"
            if self._is_empty_parent(current, candidates, i, content):
                # 找到所有直接子节点
                children = self._get_direct_children(current, candidates, i)
                
                if children:
                    # 将父节点的简短内容分发到每个子节点
                    parent_content = self._extract_content(current, candidates, i, content)
                    
                    for child_idx in children:
                        child = candidates[child_idx]
                        # 标记父节点信息
                        child['parent_title'] = current['title']
                        child['parent_content'] = parent_content.strip()
                    
                    # 跳过父节点，不将其加入最终结果
                    i += 1
                    continue
            
            merged.append(current)
            i += 1
        
        return merged


    def _is_empty_parent(self, candidate: Dict, all_candidates: List[Dict], 
                        current_idx: int, content: str) -> bool:
        """判断是否是"空父节点"（内容少且有子节点）"""
        
        # 1. 检查是否有下一个标题
        if current_idx + 1 >= len(all_candidates):
            return False
        
        next_candidate = all_candidates[current_idx + 1]
        
        # 2. 下一个标题必须是更深层级（子节点）
        if next_candidate['level'] <= candidate['level']:
            return False
        
        # 3. 检查当前节点的内容长度
        # 提取当前标题到下一个标题之间的内容
        section_content = content[candidate['end_pos']:next_candidate['start_pos']].strip()
        
        # 如果内容少于200字符，认为是"空父节点"
        if len(section_content) < 200:
            return True
        
        return False


    def _get_direct_children(self, parent: Dict, all_candidates: List[Dict], 
                            parent_idx: int) -> List[int]:
        """获取直接子节点的索引列表"""
        children = []
        parent_level = parent['level']
        
        for i in range(parent_idx + 1, len(all_candidates)):
            candidate = all_candidates[i]
            
            # 遇到同级或更高级别的标题，停止
            if candidate['level'] <= parent_level:
                break
            
            # 只收集直接子节点（level = parent_level + 1）
            if candidate['level'] == parent_level + 1:
                children.append(i)
        
        return children


    def _extract_content(self, candidate: Dict, all_candidates: List[Dict], 
                        current_idx: int, content: str) -> str:
        """提取某个标题的内容（到下一个同级或更高级标题为止）"""
        
        start = candidate['end_pos']
        
        # 查找结束位置
        end = len(content)
        for i in range(current_idx + 1, len(all_candidates)):
            next_candidate = all_candidates[i]
            if next_candidate['level'] <= candidate['level']:
                end = next_candidate['start_pos']
                break
        
        return content[start:end].strip()

    def _llm_analyze(self, candidates: List[Dict], toc: str = None) -> List[Dict]:
        """LLM分析选择章节（支持分批处理）"""
        
        # 定义每批的最大候选数
        MAX_BATCH_SIZE = 300  # 可根据 token 限制调整
        
        # 如果候选数超过阈值，分批处理
        if len(candidates) > MAX_BATCH_SIZE:
            print(f"候选数 {len(candidates)} 超过阈值，分批处理...")
            return self._llm_analyze_batched(candidates, toc, MAX_BATCH_SIZE)
        
        # 单批处理
        return self._llm_analyze_single_batch(candidates, toc)

    def _llm_analyze_batched(self, candidates: List[Dict], toc: str, batch_size: int) -> List[Dict]:
        """分批调用 LLM 分析"""
        all_selected = []
        total_batches = (len(candidates) + batch_size - 1) // batch_size
        
        for i in range(0, len(candidates), batch_size):
            batch = candidates[i:i + batch_size]
            batch_num = i // batch_size + 1
            
            print(f"处理第 {batch_num}/{total_batches} 批，候选数: {len(batch)}")
            
            try:
                selected = self._llm_analyze_single_batch(batch, toc, batch_num, total_batches)
                all_selected.extend(selected)
            except Exception as e:
                self.llm_client.logger.warning(f"第 {batch_num} 批处理失败: {e}")
                # 失败时使用备用方案
                fallback = [{'candidate_id': c['id'], 'confidence': 0.5, 'reason': 'batch_fallback'} 
                        for c in batch if c['has_content']]
                all_selected.extend(fallback)
        
        # 去重和排序
        all_selected = self._deduplicate_selections(all_selected)
        
        print(f"分批处理完成，共选择 {len(all_selected)} 个章节")
        return all_selected

    def _llm_analyze_single_batch(self, candidates: List[Dict], toc: str = None, 
                                batch_num: int = None, total_batches: int = None) -> List[Dict]:
        """单批 LLM 分析"""
        
        # 准备数据
        candidate_data = []
        for c in candidates:
            candidate_data.append({
                'id': c['id'],
                'level': c['level'],
                'title': c['title'],
                'has_substantial_content': c['has_content'],
                'preview': c['after_context']
            })
        
        prompt = get_chapter_chunk(toc, batch_num, total_batches, candidate_data)
        try:
            response = self.llm_client.chat_completion(
                messages=[{"role": "user", "content": prompt}],
            )
            json_match = re.search(r'```json\s*\n(.*?)\n```', response, re.DOTALL)
            if json_match:
                result = json_match.group(1)
            else:
                result = response.strip()
            result = json.loads(result)
            return result.get('selected', [])
        except Exception as e:
            self.llm_client.logger.warning(f"LLM分析失败: {e}")
            # 备用方案
            return [{'candidate_id': c['id'], 'confidence': 0.7, 'reason': 'fallback'} 
                for c in candidates if c['has_content']]

    def _deduplicate_selections(self, selections: List[Dict]) -> List[Dict]:
        """去重并按候选ID排序"""
        
        # 使用字典去重，保留高置信度的
        unique_selections = {}
        
        for sel in selections:
            cid = sel['candidate_id']
            if cid not in unique_selections:
                unique_selections[cid] = sel
            else:
                # 如果已存在，保留置信度更高的
                if sel.get('confidence', 0) > unique_selections[cid].get('confidence', 0):
                    unique_selections[cid] = sel
        
        # 按候选ID排序
        result = sorted(unique_selections.values(), key=lambda x: x['candidate_id'])
        
        return result

    
    def _calculate_ranges(self, selected: List[Dict], candidates: List[Dict], content: str) -> List[Dict]:
        """计算章节范围"""
        chapters = []
        
        for sel in selected:
            cid = sel['candidate_id']
            if cid >= len(candidates):
                continue
                
            candidate = candidates[cid]
            
            # 基础信息
            chapter = {
                'title': candidate['title'],
                'level': candidate['level'],
                'line_num': candidate['line_num'],
                'start_pos': candidate['start_pos'],
                'confidence': sel.get('confidence', 0.5),
                'reason': sel.get('reason', '')
            }
            
            chapters.append(chapter)
        
        # 按位置排序
        chapters.sort(key=lambda x: x['start_pos'])
        
        # 计算结束位置
        for i, chapter in enumerate(chapters):
            if i < len(chapters) - 1:
                chapter['end_pos'] = chapters[i + 1]['start_pos']
            else:
                chapter['end_pos'] = len(content)
            
            # 提取内容
            chapter['content'] = content[chapter['start_pos']:chapter['end_pos']].strip()
        
        return chapters
    
    def to_chunks(self, chapters: List[Dict]) -> List[DocumentChunk]:
        """转换为DocumentChunk"""
        chunks = []
        for i, chapter in enumerate(chapters):
            chunk = DocumentChunk(
                id=str(i),
                content=chapter['content'],
                start_pos=chapter['start_pos'],
                end_pos=chapter['end_pos'],
                metadata={
                    'title': chapter['title'],
                    'level': chapter['level'],
                    'confidence': chapter['confidence'],
                    'reason': chapter.get('reason', '')
                }
            )
            chunks.append(chunk)
        return chunks

    def _serialize_chunk(self, chunk: DocumentChunk) -> Dict[str, Any]:
        """序列化chunk"""
        return {
            "id": chunk.id,
            "content": chunk.content,
            "start_pos": chunk.start_pos,
            "end_pos": chunk.end_pos,
            "metadata": chunk.metadata
        }
    
    def serialize_chunks(self, chunks):
        return [self._serialize_chunk(chunk) for chunk in chunks]
    


class ChunkBasedXmlGenerator:
    """基于chunk的xml生成器 - 支持并行处理"""
    
    def __init__(self, data: List[Any], llm_client, output_dir: str = "output"):
        """
        初始化基于chunk的xml生成器
        
        Args:
            data: 包含chunks的数据字典
            llm_client: LLM客户端实例
            output_dir: 输出目录路径
        """
        self.chunks = data
        self.llm_client = llm_client
        self.output_dir = output_dir
        self.logger = logging.getLogger("ChunkBasedXmlGenerator")
        
        # 添加线程安全的文件保存锁
        self._file_lock = threading.Lock()
        
        # 创建输出目录结构
        self._setup_output_directories()
        
        self.logger.info(f"初始化完成: {len(self.chunks)}个chunks")
        self.logger.info(f"输出目录: {self.output_dir}")
    
    def _setup_output_directories(self):
        """创建输出目录结构"""
        directories = [
            self.output_dir,
            os.path.join(self.output_dir, "xml_by_chunk"),
            os.path.join(self.output_dir, "topics_by_chunk"),
            os.path.join(self.output_dir, "logs")
        ]
        
        for directory in directories:
            os.makedirs(directory, exist_ok=True)
        
        self.logger.info("输出目录结构创建完成")
    
    def get_chunk_by_id(self, chunk_id: str) -> Optional[Dict]:
        """根据ID获取chunk"""
        for chunk in self.chunks:
            if chunk['id'] == chunk_id:
                return chunk
        return None
    
    def generate_wiki_topics_for_chunk(self, chunk_id: str, max_topics: int = 2) -> List[str]:
        """为指定chunk生成wiki主题建议"""
        chunk = self.get_chunk_by_id(chunk_id)
        if not chunk:
            self.logger.warning(f"未找到chunk_id: {chunk_id}")
            return []
        
        # 使用LLM生成主题建议
        topics = self._generate_topics_with_llm(chunk, max_topics)
        return topics
    
    def _generate_topics_with_llm(self, chunk: Dict, max_topics: int) -> List[str]:
        """使用LLM生成主题建议"""
        
        # 准备chunk信息
        chunk_info = f"**章节标题**: {chunk.get('metadata', {}).get('title', '未知')}\n"
        snippet, cut = truncate_by_whitespace_words(chunk['content'], max_words=30000)
        chunk_info += f"**章节内容**: {snippet}{'...' if cut else ''}\n"

        system_prompt = gen_topic_from_chunk_system_prompt(max_topics)
        user_prompt = gen_topic_from_chunk_user_prompt(max_topics, chunk_info)

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]
        
        try:
            response = self.llm_client.chat_completion(messages, temperature=0.6)
            
            # 解析主题列表
            topics = []
            for line in response.strip().split('\n'):
                line = line.strip()
                if line.startswith('-') or line.startswith('*'):
                    topic = line[1:].strip()
                    if topic:
                        topics.append(topic)
                elif line and not line.startswith('#'):
                    topics.append(line)
            max_topics = min(len(topics), max_topics)
            return topics[:max_topics]
            
        except Exception as e:
            self.logger.error(f"生成主题失败: {e}")
            return []

    def generate_xml_analysis_for_chunk(self, chunk_id: str) -> str:
        """为指定chunk生成XML格式的结构化分析（单轮）"""
        
        chunk = self.get_chunk_by_id(chunk_id)
        if not chunk:
            self.logger.warning(f"未找到chunk_id: {chunk_id}")
            return ""
        
        # 单次调用LLM生成完整XML
        xml_content = self._call_llm_for_xml(chunk)
        
        return xml_content

    def _call_llm_for_xml(self, chunk: Dict) -> str:
        """调用LLM生成XML格式的结构化分析"""
        
        chunk_title = chunk.get('metadata', {}).get('title', '未知')
        chunk_content = chunk['content']
        
        # 截断处理
        snippet, cut = truncate_by_whitespace_words(chunk_content, max_words=30000)
        
        # 构建内容信息
        chunk_info = f"""**Chapter/Section Title**: {chunk_title}

**Complete Content** (this is the only basis for your analysis):
{'='*60}
{snippet}
{'='*60}
{'[Note: Content truncated, use only the visible content above]' if cut else '[Above is the complete content]'}
"""
        system_prompt = gen_xml_note_from_chunk_system_prompt()
        # 用户提示
        user_prompt = gen_xml_note_from_chunk_user_prompt(chunk_info)

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]
        
        try:
            response = self.llm_client.chat_completion(messages, temperature=0.3)
            
            # 清理可能的markdown代码块包裹
            xml_content = response.strip()
            
            # 移除可能的 ```xml 包裹  
            if xml_content.startswith('```xml'):
                xml_content = xml_content[6:]
            if xml_content.startswith('```'):  
                xml_content = xml_content[3:]  
            if xml_content.endswith('```'):
                xml_content = xml_content[:-3]
            
            xml_content = xml_content.strip()            
            return xml_content
            
        except Exception as e:
            self.logger.error(f"生成XML失败: {e}")
            return ""

    def _process_single_chunk_with_topics(self, chunk_info: Tuple[int, Dict], 
                                         generate_topics: bool = True, 
                                         max_topics: int = 2) -> Tuple[str, str, List[str]]:
        """处理单个chunk（包含topic生成，用于并行）"""
        
        i, chunk = chunk_info
        chunk_id = chunk['id']
        chunk_title = chunk.get('metadata', {}).get('title', f'Chunk {chunk_id}')
        
        thread_logger = logging.getLogger(f"Worker-{chunk_id}")
        thread_logger.info(f"开始分析 {i}/{len(self.chunks)}: {chunk_title}")
        
        try:
            start_time = time.time()
            
            # 生成XML分析
            xml_content = self.generate_xml_analysis_for_chunk(chunk_id)
            
            # 生成主题（可选）
            topics = []
            if generate_topics:
                thread_logger.info(f"{chunk_id} 开始生成主题...")
                topics = self.generate_wiki_topics_for_chunk(chunk_id, max_topics)
                thread_logger.info(f"{chunk_id} 生成了 {len(topics)} 个主题")
            
            elapsed = time.time() - start_time
            
            if xml_content:
                thread_logger.info(f"{chunk_id} 完成，耗时{elapsed:.1f}秒")
            else:
                thread_logger.warning(f"{chunk_id} 生成失败")
                
            return chunk_id, xml_content, topics
            
        except Exception as e:
            thread_logger.error(f"处理 {chunk_id} 出错: {e}")
            return chunk_id, "", []

    def _process_single_chunk(self, chunk_info: Tuple[int, Dict]) -> Tuple[str, str]:
        """处理单个chunk（用于并行，仅XML）"""
        
        i, chunk = chunk_info
        chunk_id = chunk['id']
        chunk_title = chunk.get('metadata', {}).get('title', f'Chunk {chunk_id}')
        
        thread_logger = logging.getLogger(f"Worker-{chunk_id}")
        thread_logger.info(f"开始分析 {i}/{len(self.chunks)}: {chunk_title}")
        
        try:
            start_time = time.time()
            xml_content = self.generate_xml_analysis_for_chunk(chunk_id)
            
            elapsed = time.time() - start_time
            
            if xml_content:
                thread_logger.info(f"{chunk_id} 完成，耗时{elapsed:.1f}秒")
            else:
                thread_logger.warning(f"{chunk_id} 生成失败")
                
            return chunk_id, xml_content
            
        except Exception as e:
            thread_logger.error(f"处理 {chunk_id} 出错: {e}")
            return chunk_id, ""

    def generate_all_xml_parallel(self, max_workers: int = 4, 
                                  generate_topics: bool = False,
                                  max_topics: int = 2) -> Dict[str, Any]:
        """
        并行生成所有XML分析
        
        Args:
            max_workers: 并行线程数
            generate_topics: 是否同时生成主题
            max_topics: 每个chunk生成的最大主题数
            
        Returns:
            包含xml和topics的结果字典
        """
        
        all_xmls = {}
        all_topics = {}
        
        self.logger.info(f"🚀 开始并行处理 {len(self.chunks)}个chunks ({max_workers}线程)")
        if generate_topics:
            self.logger.info(f"📝 同时生成主题 (每个chunk最多{max_topics}个)")
        
        start_time = time.time()
        chunk_infos = [(i+1, chunk) for i, chunk in enumerate(self.chunks)]
        
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            if generate_topics:
                # 包含主题生成
                future_to_chunk = {
                    executor.submit(self._process_single_chunk_with_topics, 
                                  chunk_info, generate_topics, max_topics): chunk_info[1]['id']
                    for chunk_info in chunk_infos
                }
                
                completed = 0
                for future in as_completed(future_to_chunk):
                    chunk_id = future_to_chunk[future]
                    try:
                        result_chunk_id, xml_content, topics = future.result()
                        all_xmls[result_chunk_id] = xml_content
                        all_topics[result_chunk_id] = topics
                        completed += 1
                        
                        progress = (completed / len(self.chunks)) * 100
                        self.logger.info(f"进度: {completed}/{len(self.chunks)} ({progress:.1f}%)")
                        
                    except Exception as e:
                        self.logger.error(f"获取 {chunk_id} 结果出错: {e}")
                        all_xmls[chunk_id] = ""
                        all_topics[chunk_id] = []
            else:
                # 仅生成XML
                future_to_chunk = {
                    executor.submit(self._process_single_chunk, chunk_info): chunk_info[1]['id']
                    for chunk_info in chunk_infos
                }
                
                completed = 0
                for future in as_completed(future_to_chunk):
                    chunk_id = future_to_chunk[future]
                    try:
                        result_chunk_id, xml_content = future.result()
                        all_xmls[result_chunk_id] = xml_content
                        completed += 1
                        
                        progress = (completed / len(self.chunks)) * 100
                        self.logger.info(f"进度: {completed}/{len(self.chunks)} ({progress:.1f}%)")
                        
                    except Exception as e:
                        self.logger.error(f"获取 {chunk_id} 结果出错: {e}")
                        all_xmls[chunk_id] = ""
        
        total_time = time.time() - start_time
        successful_chunks = sum(1 for content in all_xmls.values() if content)
        
        self.logger.info(f"🎉 完成！")
        self.logger.info(f"   耗时: {total_time:.1f}秒")
        self.logger.info(f"   成功: {successful_chunks}/{len(self.chunks)}个chunks")
        
        # 保存XML结果
        self.save_combined_xml(all_xmls)
        
        # 保存主题结果（如果有）
        if generate_topics:
            self.save_all_topics(all_topics)
        
        # 生成清单
        manifest_path = self.generate_file_manifest(all_xmls, all_topics if generate_topics else {})
        
        return {
            'xmls': all_xmls,
            'topics': all_topics if generate_topics else {},
            'manifest_path': manifest_path
        }

    def save_combined_xml(self, results: Dict[str, str]):
        """保存合并的XML文件"""
        
        xml_path = os.path.join(self.output_dir, "structured_analysis.xml")
        
        with self._file_lock:
            with open(xml_path, 'w', encoding='utf-8') as f:
                f.write('<?xml version="1.0" encoding="UTF-8"?>\n')
                f.write(f'<!-- Generation time: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")} -->\n')
                f.write(f'<!-- Total chunks: {len(results)} -->\n')
                f.write('<reports>\n')
                
                for chunk_id in sorted(results.keys()):
                    xml_content = results[chunk_id]
                    if xml_content:
                        # 添加缩进
                        indented = '\n'.join('  ' + line if line.strip() else line 
                                            for line in xml_content.split('\n'))
                        f.write(indented)
                        f.write('\n\n')
                
                f.write('</reports>\n')
        
        self.logger.info(f"📄 合并XML已保存: {xml_path}")
        
        # 同时保存单独的chunk XML文件
        chunk_dir = os.path.join(self.output_dir, "xml_by_chunk")
        
        for chunk_id, xml_content in results.items():
            if xml_content:
                chunk = self.get_chunk_by_id(chunk_id)
                chunk_title = chunk.get('metadata', {}).get('title', 'Unknown') if chunk else 'Unknown'
                
                # 使用安全的文件名
                safe_filename = self._sanitize_filename(f"{chunk_id}_{chunk_title}")
                chunk_xml_path = os.path.join(chunk_dir, f"{safe_filename}.xml")
                
                with open(chunk_xml_path, 'w', encoding='utf-8') as f:
                    f.write('<?xml version="1.0" encoding="UTF-8"?>\n')
                    f.write(f'<!-- Chunk ID: {chunk_id} -->\n')
                    f.write(f'<!-- Title: {chunk_title} -->\n')
                    f.write('<reports>\n')
                    f.write('  ' + xml_content.replace('\n', '\n  '))
                    f.write('\n</reports>\n')
        
        self.logger.info(f"📁 单独XML已保存至: {chunk_dir}")

    def save_all_topics(self, topics_dict: Dict[str, List[str]]):
        """保存所有主题到文件"""
        
        topics_dir = os.path.join(self.output_dir, "topics_by_chunk")
        
        # 保存合并的主题文件
        all_topics_path = os.path.join(self.output_dir, "all_topics.json")
        with open(all_topics_path, 'w', encoding='utf-8') as f:
            json.dump(topics_dict, f, ensure_ascii=False, indent=2)
        
        self.logger.info(f"📝 合并主题文件已保存: {all_topics_path}")
        
        # 保存单独的主题文件
        for chunk_id, topics in topics_dict.items():
            if topics:
                chunk = self.get_chunk_by_id(chunk_id)
                chunk_title = chunk.get('metadata', {}).get('title', 'Unknown') if chunk else 'Unknown'
                
                safe_filename = self._sanitize_filename(f"{chunk_id}_{chunk_title}")
                topic_file_path = os.path.join(topics_dir, f"{safe_filename}_topics.txt")
                
                with open(topic_file_path, 'w', encoding='utf-8') as f:
                    f.write(f"Chunk ID: {chunk_id}\n")
                    f.write(f"Title: {chunk_title}\n")
                    f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                    f.write("="*60 + "\n\n")
                    f.write("Topics:\n")
                    for i, topic in enumerate(topics, 1):
                        f.write(f"{i}. {topic}\n")
        
        self.logger.info(f"📁 单独主题文件已保存至: {topics_dir}")
    
    def _sanitize_filename(self, filename: str) -> str:
        """清理文件名，移除不安全字符"""
        # 替换不安全字符
        unsafe_chars = ['/', '\\', ':', '*', '?', '"', '<', '>', '|']
        for char in unsafe_chars:
            filename = filename.replace(char, '_')
        
        # 限制长度
        if len(filename) > 200:
            filename = filename[:200]
        
        return filename
    
    def generate_file_manifest(self, xml_results: Dict[str, str], 
                               topic_results: Dict[str, List[str]]) -> str:
        """生成文件清单，便于后期对齐"""
        
        manifest_data = {
            "generation_time": datetime.now().isoformat(),
            "total_chunks": len(self.chunks),
            "successful_xmls": sum(1 for v in xml_results.values() if v),
            "total_topics": sum(len(topics) for topics in topic_results.values()),
            "output_directory": self.output_dir,
            "chunk_details": []
        }
        
        # 构建详细映射
        for chunk in self.chunks:
            chunk_id = chunk['id']
            chunk_title = chunk.get('metadata', {}).get('title', 'Unknown')
            
            chunk_detail = {
                "chunk_id": chunk_id,
                "chunk_title": chunk_title,
                "has_xml": chunk_id in xml_results and bool(xml_results[chunk_id]),
                "xml_file": f"xml_by_chunk/{self._sanitize_filename(f'{chunk_id}_{chunk_title}')}.xml" 
                           if chunk_id in xml_results and xml_results[chunk_id] else None,
                "topics": topic_results.get(chunk_id, []),
                "topic_count": len(topic_results.get(chunk_id, [])),
                "topic_file": f"topics_by_chunk/{self._sanitize_filename(f'{chunk_id}_{chunk_title}')}_topics.txt"
                             if chunk_id in topic_results and topic_results[chunk_id] else None
            }
            
            manifest_data["chunk_details"].append(chunk_detail)
        
        # 保存清单文件
        manifest_path = os.path.join(self.output_dir, "generation_manifest.json")
        try:
            with open(manifest_path, 'w', encoding='utf-8') as f:
                json.dump(manifest_data, f, ensure_ascii=False, indent=2)
            
            self.logger.info(f"📋 文件清单已保存: {manifest_path}")
            return manifest_path
            
        except Exception as e:
            self.logger.error(f"保存文件清单失败: {e}")
            return ""

def save_to_json(data: Any, filepath: str, ensure_dir: bool = True):
    """
    保存数据到JSON文件
    
    Args:
        data: 要保存的数据（任何可JSON序列化的数据）
        filepath: 保存路径（如 "output/results.json"）
        add_metadata: 是否添加时间戳等元数据
        ensure_dir: 是否自动创建目录
        
    Returns:
        保存的文件路径
        
    Example:
        # 基本使用
        save_to_json({"key": "value"}, "output/data.json")
        
        # 带元数据
        save_to_json(results, "output/results.json", add_metadata=True)
    """
    # 确保文件名有.json后缀
    if not filepath.endswith('.json'):
        filepath = f"{filepath}.json"
    
    # 创建目录
    if ensure_dir:
        directory = os.path.dirname(filepath)
        if directory:
            os.makedirs(directory, exist_ok=True)
    
    # 保存文件
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    
    print(f"✅ 已保存到: {filepath}")
    return filepath          

def main(pdf_file_path, output_path, client, llm_client, suffix, md_text_file = None):
    """主调用函数 - 运行chunk到XML的完整流程"""
    
    # 配置日志
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler('chunk_xml_generation.log', encoding='utf-8'),
            logging.StreamHandler()
        ]
    )
    
    logger = logging.getLogger("Main")
    
    try:
        # ========================================
        # 1. 准备数据和客户端
        # ========================================
        logger.info("="*60)
        logger.info("开始加载数据和初始化客户端")
        logger.info("="*60)

        if not os.path.exists(pdf_file_path):
            logger.error(f"数据文件不存在: {pdf_file_path}")
            return
        if not md_text_file:
            md_text = parse_pdf(pdf_file_path, output_path, client)
        else:
            md_text = md_text_file

        doc_chapter_extractor = LLMDocChapterExtractor(llm_client)
        md_chunks = doc_chapter_extractor.process(md_text)
        md_chunks_json = doc_chapter_extractor.serialize_chunks(md_chunks)
        save_to_json(md_chunks_json, f"{output_path}/chunks_data_{suffix}.json")

        # ========================================
        # 2. 初始化生成器
        # ========================================

        generator = ChunkBasedXmlGenerator(
            data=md_chunks_json,
            llm_client=llm_client,
            output_dir=output_path
        )
        
        # ========================================
        # 3. 运行并行生成
        # ========================================
        logger.info("\n" + "="*60)
        logger.info("开始并行生成XML和主题")
        logger.info("="*60 + "\n")
        
        results = generator.generate_all_xml_parallel(
            max_workers=16,          # 并行线程数，根据你的系统调整
            generate_topics=True,   # 是否生成主题
            max_topics=10           # 每个chunk最多生成几个主题
        )
        
        # ========================================
        # 4. 输出统计信息
        # ========================================
        logger.info("\n" + "="*60)
        logger.info("生成完成！统计信息:")
        logger.info("="*60)
        
        xml_count = sum(1 for v in results['xmls'].values() if v)
        topic_count = sum(len(topics) for topics in results['topics'].values())
        
        logger.info(f"✅ 成功生成XML: {xml_count}/{len(md_chunks)}")
        logger.info(f"✅ 成功生成主题: {topic_count} 个")
        logger.info(f"📂 输出目录: {output_path}")
        logger.info(f"📋 清单文件: {results['manifest_path']}")
        
        # ========================================
        # 5. 验证输出文件
        # ========================================
        logger.info("\n文件结构:")
        logger.info(f"  {output_path}/")
        logger.info(f"    ├── structured_analysis.xml    (合并的XML)")
        logger.info(f"    ├── all_topics.json            (合并的主题)")
        logger.info(f"    ├── generation_manifest.json   (文件清单)")
        logger.info(f"    ├── xml_by_chunk/              (单独的XML文件)")
        logger.info(f"    └── topics_by_chunk/           (单独的主题文件)")
        
        logger.info("\n" + "="*60)
        logger.info("🎉 全部完成!")
        logger.info("="*60)
        
    except Exception as e:
        logger.error(f"❌ 运行出错: {e}", exc_info=True)
        raise

def read_md_file(file_path):
    """
    读取 Markdown 文件内容
    
    Args:
        file_path: MD 文件路径
        
    Returns:
        str: 文件内容
    """
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        return content
    except FileNotFoundError:
        print(f"文件未找到: {file_path}")
        return None
    except Exception as e:
        print(f"读取文件时出错: {e}")
        return None
    
if __name__ == "__main__":

    llm_api_key = os.getenv("O3_MINI_API")
    llm_base_url = os.getenv("O3_MINI_URL")

    mathpix_api_id = os.getenv("MATHAPI_ID")
    mathpix_api_key = os.getenv("MATHPIX_API_KEY")

    client = MathpixClient(
        app_id = mathpix_api_id,
        app_key = mathpix_api_key
    )

    user_id = 123
    file_path = "/instrument/zhen_2/llm/textbook/textbook_wiki_agent/textbook_case/David_tong/tasi.pdf"
    # md_file_path = "/instrument/zhen_2/llm/textbook/textbook_wiki_agent/wiki_generatorv1/stem_wiki_files/朗道理论物理教程(卷01)-力学(第5版).md"
    # md_text_file = read_md_file(md_file_path)
    # print('wz test md file test: ', md_text_file[:1000])
    output_path = "/instrument/zhen_2/llm/textbook/textbook_wiki_agent/wiki_generatorv1/stem_wiki_david_tong/tasi"
    suffix = 'l2'

    llm_client = OpenAIClient(api_key=llm_api_key, model_name="o3-mini", base_url = llm_base_url)
    # llm_client = LiteLLMClient()
    main(file_path, output_path, client, llm_client, suffix)