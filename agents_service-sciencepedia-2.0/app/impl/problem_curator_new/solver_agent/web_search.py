import aiohttp
import asyncio
import json
import logging
import os
from typing import Any, Dict, Optional
from dotenv import load_dotenv
load_dotenv()

"""
简洁独立的 Web 搜索工具，直接调用 searchapi.io（Google Scholar）。

环境变量：
- SEARCHAPI_API_KEY（必填）：searchapi.io 提供的 key。
- SEARCHAPI_ENGINE（可选）：默认 google。
- SEARCHAPI_TOP_K（可选）：默认 10。
"""

SEARCHAPI_API_KEY = os.getenv("SEARCHAPI_API_KEY", "").strip()
SEARCHAPI_ENGINE = os.getenv("SEARCHAPI_ENGINE", "google").strip()
DEFAULT_TOP_K = int(os.getenv("SEARCHAPI_TOP_K", "10"))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
log = logging.getLogger(__name__)


async def _search_api(
    session: aiohttp.ClientSession,
    query: str,
    top_k: int,
) -> Dict[str, Any]:
    if not SEARCHAPI_API_KEY:
        raise RuntimeError("SEARCHAPI_API_KEY 未设置，无法调用 searchapi.io")

    url = "https://www.searchapi.io/api/v1/search"
    params = {
        "engine": SEARCHAPI_ENGINE or "google_scholar",
        "q": query,
        "num": top_k,
    }
    headers = {"Authorization": f"Bearer {SEARCHAPI_API_KEY}"}

    # 如果 session 没有设置超时，则在请求级别设置超时
    # 使用 ClientTimeout 对象分别设置连接超时和读取超时
    # 连接超时：30秒（建立连接的时间）
    # 读取超时：120秒（等待响应的时间）
    # 总超时：150秒（整个请求的最大时间）
    if session.timeout is None or session.timeout.total is None:
        timeout = aiohttp.ClientTimeout(
            total=150,      # 总超时时间
            connect=30,     # 连接超时时间
            sock_read=120,  # 读取超时时间
        )
    else:
        # 使用 session 的默认超时配置
        timeout = None

    try:
        async with session.get(url, params=params, headers=headers, timeout=timeout) as resp:
            resp.raise_for_status()
            return await resp.json()
    except asyncio.TimeoutError:
        log.error(f"搜索请求超时: query={query}, top_k={top_k}")
        raise RuntimeError(f"搜索请求超时，请稍后重试。查询: {query}")
    except aiohttp.ClientError as e:
        log.error(f"搜索请求失败: {e}, query={query}")
        raise RuntimeError(f"搜索请求失败: {str(e)}")


async def google_search(
    query: str,
    top_k: int = DEFAULT_TOP_K,
    session: Optional[aiohttp.ClientSession] = None,
) -> Dict[str, Any]:
    """
    调用 searchapi.io 的 Google Scholar 搜索。
    
    注意：如果传入的 session 已有超时配置，将使用该配置；否则使用默认超时配置。
    """
    owns_session = session is None
    if owns_session:
        # 为新建的 session 设置默认超时配置
        timeout = aiohttp.ClientTimeout(
            total=150,
            connect=30,
            sock_read=120,
        )
        connector = aiohttp.TCPConnector(limit=10, limit_per_host=5)
        session = aiohttp.ClientSession(timeout=timeout, connector=connector)

    try:
        return await _search_api(session, query, top_k)
    except Exception as e:
        log.error(f"google_search 执行失败: {e}, query={query}")
        raise
    finally:
        if owns_session:
            await session.close()


if __name__ == "__main__":
    async def _demo():
        result = await google_search("machine learning", top_k=5)
        print(json.dumps(result, ensure_ascii=False, indent=2))

    asyncio.run(_demo())
