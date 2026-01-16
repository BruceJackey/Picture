import asyncio
import json
import logging
import os
import time
import traceback
from typing import Any, Dict, List, Optional, Tuple

import aiohttp
from openai import AsyncOpenAI
from dotenv import load_dotenv
import httpx
load_dotenv()

"""
自包含的网页抓取 + LLM 解析工具，移除本地回环服务和项目路径依赖。

环境变量：
- OPENAI_API_KEY（必填）：LLM 调用凭证。
- OPENAI_BASE_URL（可选）：自定义 OpenAI 兼容 URL。
- OPENAI_MODEL（可选）：主模型，默认 gpt-5。
- OPENAI_FALLBACK_MODEL（可选）：回退模型，默认与主模型一致。
- WEB_PARSE_TIMEOUT（可选）：LLM 调用超时时间（秒），默认 300 秒。

注意：如果遇到连接超时，可能是 HTTP 代理设置问题。检查环境变量中的 HTTP_PROXY/HTTPS_PROXY。
"""

USE_PROMPT = {
    "search_conclusion": (
        "Please analyze the provided web content and extract the information "
        "most relevant to the user's question. User: {user}\nContent: {info}"
    )
}
USE_LLM = os.getenv("OPENAI_MODEL", "gpt-5").strip() or "gpt-5"
BASE_MODEL = os.getenv("OPENAI_FALLBACK_MODEL", USE_LLM).strip() or USE_LLM
OPENAI_API_KEY = os.getenv("DAVINCI_OPENAI_API_KEY", "").strip()
OPENAI_API_BASE = os.getenv("DAVINCI_OPENAI_API_BASE", "").strip() or None
# 默认超时时间（秒），可通过环境变量覆盖
DEFAULT_TIMEOUT = int(os.getenv("WEB_PARSE_TIMEOUT", "600"))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
log = logging.getLogger(__name__)


# --------------------------------------------------------------------------- #
# 辅助：分片与 LLM 调用
# --------------------------------------------------------------------------- #
def split_chunks(text: str, model: str, max_tokens: int = 120000) -> List[str]:
    """
    粗略按字符切片，避免 tokenizer 开销。
    
    约定：1 token ≈ 4 字符，保守使用 3.5 倍放大，降低超长风险。
    """
    # 保守估算字符上限
    char_limit = int(max_tokens * 3.5)
    if len(text) <= char_limit:
        return [text]
    chunks = []
    for i in range(0, len(text), char_limit):
        chunks.append(text[i : i + char_limit])
    return chunks


async def llm_call(prompt: str, model_name: str, timeout: int = 300) -> str:
    """
    自包含的 LLM 调用。默认使用 OpenAI 兼容接口，需设置 OPENAI_API_KEY。
    
    Args:
        prompt: 要发送的提示词
        model_name: 模型名称
        timeout: 超时时间（秒），默认 300 秒
    """
    if not OPENAI_API_KEY:
        raise RuntimeError("DAVINCI_OPENAI_API_KEY 未设置，无法调用 LLM")

    # 设置超时配置：连接超时 60 秒，读取超时由 timeout 参数控制
    # from httpx import Timeout
    # timeout_config = Timeout(connect=300, read=timeout, write=300, pool=300)
    
    log.info(f"[llm_call]: model_name: {model_name}, api_key: {OPENAI_API_KEY[:7]}***, base_url: {OPENAI_API_BASE}, timeout: {timeout}")
    
    # 创建自定义传输层，显式禁用代理
    transport = httpx.AsyncHTTPTransport(
        proxy=None,  # 关键：禁用代理
        limits=httpx.Limits(
            max_connections=100,
            max_keepalive_connections=20,
        ),
        retries=0,
    )
    
    # 创建自定义 HTTP 客户端
    http_client = httpx.AsyncClient(
        transport=transport,
        timeout=httpx.Timeout(
            timeout,  # 总超时
            connect=30.0,  # 连接超时
            read=timeout,  # 读取超时
            write=30.0,  # 写入超时
            pool=30.0,  # 连接池超时
        ),
    )
    client = AsyncOpenAI(
        api_key=OPENAI_API_KEY, 
        base_url=OPENAI_API_BASE,
        http_client=http_client,
        max_retries=0,  # 最多重试 2 次
    )
    try:
        resp = await client.chat.completions.create(
            model=model_name,
            messages=[{"role": "user", "content": prompt}],
        )
    except Exception as e:
        log.error(f"[llm_call]: error: {e}")
        raise e
    return resp.choices[0].message.content


# --------------------------------------------------------------------------- #
# 网页抓取（兼容原 tool_api.fetch_web_api 返回格式）
# --------------------------------------------------------------------------- #
async def fetch_web_content(
    url: str, session: Optional[aiohttp.ClientSession] = None
) -> Tuple[bool, str]:
    """
    直接抓取网页内容，返回 (is_ok, html)。
    """
    owns_session = session is None
    if owns_session:
        session = aiohttp.ClientSession()

    try:
        async with session.get(url, timeout=120) as resp:
            resp.raise_for_status()
            data = await resp.text()
    except Exception as e:
        if owns_session:
            await session.close()
        log.error(f"抓取网页失败: {e}")
        return False, ""
    finally:
        if owns_session:
            await session.close()

    return True, data


# --------------------------------------------------------------------------- #
# 核心处理逻辑
# - 使用 split_chunks 对长文本截断，避免超出模型上下文
# - 默认不返回结构化 JSON，而是返回原始字符串
# --------------------------------------------------------------------------- #
async def read_html(text: str, user_prompt: str, model: str, timeout: int = DEFAULT_TIMEOUT) -> Any:
    chunks = split_chunks(text, model)
    chunks = chunks[:1]  # 仅取第一个 chunk，保证长度可控
    template = USE_PROMPT["search_conclusion"]
    final_prompt = template.format(user=user_prompt, info=chunks[0])
    log.info(f"Process words num: {len(final_prompt)}")
    answer = await llm_call(final_prompt, model, timeout=timeout)
    # return _get_contents(answer)
    return answer


async def parse_htmlpage(url: str, user_prompt: str = "", llm: Optional[str] = None, timeout: int = DEFAULT_TIMEOUT):
    """
    解析网页内容
    
    Args:
        url: 要解析的网页 URL
        user_prompt: 用户查询/问题
        llm: 指定使用的模型，如果为 None 则使用默认模型
        timeout: LLM 调用超时时间（秒），默认 300 秒
    """
    log.info(f"===================== url:{url}, query:{user_prompt} ======================")
    try:
        begin_time = time.time()
        is_fetch, text = await fetch_web_content(url)
        if not is_fetch:
            log.error(
                f"Failed to get web content. url:{url}, query:{user_prompt}, "
                f"error:{traceback.format_exc()}"
            )
            return {"content": "failed to fetch web content", "urls": [], "score": -1}
        log.info(f"获取网页时间：{time.time() - begin_time}")

        model_to_use = llm if llm else USE_LLM
        try:
            log.info(f"使用 {model_to_use} 解析网页，超时设置: {timeout}秒")
            begin_time = time.time()
            result = await read_html(text, user_prompt, model=model_to_use, timeout=timeout)
            log.info(f"解析网页时间：{time.time() - begin_time}")
            log.info(f"result:{result}")
            return result
        except Exception as e:
            fallback_model = BASE_MODEL
            log.error(f"使用 {fallback_model} 回退解析网页：{e}")
            # 回退时使用更短的超时时间，避免再次长时间等待
            fallback_timeout = min(timeout, 180)
            result = await read_html(text, user_prompt, model=fallback_model, timeout=fallback_timeout)
            log.info(f"result:{result}")
            return result

    except Exception as e:
        log.error(f"解析出错: {str(e)},{traceback.format_exc()}")
        return {"content": "failed to parse web content", "urls": [], "score": -1}


def _get_contents(response: str):
    try:
        json_start = response.find("{")
        json_end = response.rfind("}") + 1
        json_str = response[json_start:json_end]
        json_str = json_str.replace("\\(", "\\\\(").replace("\\)", "\\\\)")
        try:
            data = json.loads(json_str)
        except Exception as e:
            log.error(f"回答格式出错: {e}")
            think_end = response.rfind("</think>")
            if think_end != -1:
                return response[think_end + len("</think>"):].strip()
            else:
                return response
        return data
    except Exception as e:
        log.error(f"返回格式出错: {str(e)}")
        return {"content": "failed to parse web content", "urls": [], "score": -1}


# --------------------------------------------------------------------------- #
# 快速测试入口
# --------------------------------------------------------------------------- #
async def main():
    # ---------- 场景1：真实网页解析 ----------
    query = "what is the content of the page"
    url = "https://example.com/"
    results = await parse_htmlpage(url, query, llm="gpt-5")
    print("Real page result:", results)

    # ---------- 场景2：超长内容截断验证 ----------
    # 目标：验证 split_chunks 的截断行为，避免超出模型上下文导致 400 token 超限错误
    # 不使用 tokenizer，改为保守的字符级切分（1 token ≈ 3.5~4 字符）
    mock_tokens_target = 120_000  # 与 split_chunks 内部 max_tokens 一致
    char_limit = int(mock_tokens_target * 3.5)
    mock_long_content = ("A long content " * 60_000)  # 约 1.2M 字符
    mock_prompt = "summarize the long content"

    before_chars = len(mock_long_content)
    truncated_result = await read_html(mock_long_content, mock_prompt, model=USE_LLM, timeout=60)
    after_chars = len(truncated_result if isinstance(truncated_result, str) else json.dumps(truncated_result))

    print(
        f"Mock long content chars before: {before_chars}, "
        f"after (result text) chars: {after_chars}, "
        f"target char limit (per chunk): {char_limit}"
    )
    print("Mock truncated result (head 200 chars):", str(truncated_result)[:200], "...")


if __name__ == "__main__":
    begin = time.time()
    asyncio.run(main())
    print(f"total time:{time.time() - begin}")
