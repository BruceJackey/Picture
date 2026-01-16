#!/usr/bin/env python3
"""
按 problem id（支持批量）：
1) 从 problems_2275-2278.json 读取每道题的 problem
2) 调用大模型仅基于 problem 抽取 keywords 并赋权重（不使用 thumbnail）
3) 以 problem（可截断）作为 text，把 keywords 作为 mixcall 参数发起检索
4) 将 keywords（processed_keywords）作为 variations，去 OpenSearch 检索问答对（problem + solutions）
5) 将 mixcall + 问答检索结果汇总成一个 JSON（按问题编号划分）

依赖：
  - openai（用于调用你们的 litellm proxy）
  - python-dotenv（读取 .env）

需要的环境变量（建议写到 /Users/dp/project/.env）：
  - LITERATURE_API_AUTH_TOKEN              # 例如 Bearer xxx
  - LITELLM_PROXY_API_BASE                 # 例如 http://8.219.58.57:4000
  - LITELLM_PROXY_API_KEY                  # 例如 sk-...
可选：
  - LITELLM_MODEL                          # 默认 gemini-2.5-pro
"""

from __future__ import annotations

import argparse
import asyncio
import http.client
import json
import os
import re
import sys
from typing import Any, Dict, List, Tuple
from urllib.parse import urlparse


DEFAULT_PROBLEMS_FILE = "/Users/dp/project/problems_2275-2278.json"
DEFAULT_MIXCALL_URL = "https://literature-sage.test.bohrium.com/api/v1/wiki_v2/article/hybrid"
DEFAULT_OUT_JSON = "/Users/dp/project/mixcall_qa_by_problem_ids.json"

VENDOR_ROOT = "/Users/dp/project/vendor"
if VENDOR_ROOT not in sys.path:
    sys.path.insert(0, VENDOR_ROOT)


def read_json(path: str) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: str, obj: Any) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def extract_json_object(text: str) -> Dict[str, Any]:
    """
    尽量从模型输出中提取 JSON（兼容模型输出带额外解释文本的情况）。
    """
    text = (text or "").strip()
    try:
        return json.loads(text)
    except Exception:
        pass
    m = re.search(r"\{[\s\S]*\}", text)
    if not m:
        raise ValueError(f"模型输出不是 JSON：{text[:2000]}")
    return json.loads(m.group(0))


def get_problem_by_id(problems: List[Dict[str, Any]], problem_id: int) -> Dict[str, Any]:
    for p in problems:
        try:
            if int(p.get("id")) == int(problem_id):
                return p
        except Exception:
            continue
    raise KeyError(f"未在 problems 文件里找到 id={problem_id}")


def llm_extract_keywords_with_weights(
    *,
    problem: str,
    tool_name: str,
    tool_unique_key: str,
    topn: int,
    temperature: float,
) -> Tuple[Dict[str, float], Dict[str, Any]]:
    """
    返回：
      - keywords: {keyword: weight}
      - raw: 方便调试的原始结构
    """
    # 延迟 import：避免某些环境没装 openai 导致脚本无法查看 -h
    from openai import OpenAI  # type: ignore

    api_base = os.getenv("LITELLM_PROXY_API_BASE", "").strip()
    api_key = os.getenv("LITELLM_PROXY_API_KEY", "").strip()
    model = os.getenv("LITELLM_MODEL", "gemini-2.5-pro").strip()
    if not api_base or not api_key:
        raise RuntimeError("缺少环境变量 LITELLM_PROXY_API_BASE / LITELLM_PROXY_API_KEY")

    client = OpenAI(api_key=api_key, base_url=api_base)

    system = (
        "你是信息抽取与检索专家。"
        "给你一个 scientific problem 的正文（problem），请你抽取用于检索的学术关键词并赋权重。"
        "要求：\n"
        f"- 只输出严格 JSON，不要 markdown，不要额外解释。\n"
        f"- 输出字段必须包含 keywords。\n"
        f"- keywords 是对象：key 为关键词（字符串），value 为权重（浮点数）。\n"
        f"- 关键词数量控制在 {topn} 个以内，优先选实体/方法/物理量/算法/模型/任务目标。\n"
        f"- **不要选择软件/工具/库/包名**（例如 {tool_name} / {tool_unique_key} 这类），它们不是学术关键词。\n"
        "- 允许选择学术方法/理论缩写（如 RHF, DFT, B3LYP, CCSD 等），但不要选择具体实现库名。\n"
        "- 权重建议范围 [0.8, 2.0]，越关键越大。\n"
        "- 尽量用英文关键词（因为原题多为英文），必要时可包含少量符号/缩写（如 RHF, DFT, B3LYP）。\n"
    )

    user = {
        "problem": problem,
        "topn": topn,
        "exclude": {
            "tool_name": tool_name,
            "tool_unique_key": tool_unique_key,
            "note": "这些是工具/库标识，不要作为关键词输出",
        },
        "output_schema": {"keywords": {"keyword": 1.0}},
    }

    resp = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(user, ensure_ascii=False)},
        ],
        temperature=temperature,
    )
    content = resp.choices[0].message.content or ""
    data = extract_json_object(content)
    kw = data.get("keywords")
    if not isinstance(kw, dict) or not kw:
        raise ValueError(f"模型返回缺少 keywords：{data}")

    # 清洗/截断到 topn，并剔除工具/库名
    tool_block = {tool_name.strip().lower(), tool_unique_key.strip().lower()}
    # 额外常见写法：去掉空格/大小写
    tool_block |= {tool_name.replace(" ", "").strip().lower(), tool_unique_key.replace(" ", "").strip().lower()}

    keywords: Dict[str, float] = {}
    for k, v in kw.items():
        if not isinstance(k, str) or not k.strip():
            continue
        kk = k.strip()
        kk_norm = kk.lower().replace(" ", "")
        if kk.lower() in tool_block or kk_norm in tool_block:
            continue
        try:
            w = float(v)
        except Exception:
            continue
        keywords[kk] = w
        if len(keywords) >= topn:
            break

    if not keywords:
        raise ValueError(f"keywords 清洗后为空：{data}")
    return keywords, data


def mixcall_post_json(full_url: str, payload_obj: Dict[str, Any], headers: Dict[str, str]) -> bytes:
    parsed = urlparse(full_url)
    host = parsed.netloc
    path = parsed.path + (f"?{parsed.query}" if parsed.query else "")

    body = json.dumps(payload_obj, ensure_ascii=False).encode("utf-8")

    if parsed.scheme == "http":
        conn = http.client.HTTPConnection(host)
    else:
        conn = http.client.HTTPSConnection(host)

    conn.request("POST", path, body=body, headers=headers)
    res = conn.getresponse()
    data = res.read()
    conn.close()
    return data


def truncate_text(s: str, max_chars: int) -> str:
    s = (s or "").strip()
    if max_chars <= 0:
        return s
    return s if len(s) <= max_chars else s[: max_chars - 3] + "..."


def processed_keywords_from_weights(keywords: Dict[str, float]) -> List[str]:
    """
    把 {keyword: weight} 转为按权重降序的 keyword 列表，作为 variations 使用。
    """
    items = [(k.strip(), float(v)) for k, v in (keywords or {}).items() if isinstance(k, str) and k.strip()]
    items.sort(key=lambda kv: kv[1], reverse=True)
    out: List[str] = []
    seen = set()
    for k, _ in items:
        if k in seen:
            continue
        seen.add(k)
        out.append(k)
    return out


async def retrieve_qa_by_variations(
    *,
    query: str,
    variations: List[str],
    count: int,
    page: int,
) -> Dict[str, Any]:
    """
    用 OpenSearch 按 query + variations 检索，并 mget 题目详情（含 problem + solutions）。
    返回结构尽量对齐 run_topic_retrieve_pipeline.py 的 queries 输出风格。
    """
    from article_writer.agents.retriever_agent import RetrieverAgent
    from article_writer.agents.prompts import prompt

    agent = RetrieverAgent()
    search = agent.opensearch_client.init_search()

    resp = await search(
        query,
        variations,
        ["problem", "solutions", "problem_thumbnail"],
        [],
        page,
        count,
    )
    hits = (resp or {}).get("hits", {}).get("hits", []) if resp is not None else []

    ids: List[str] = []
    scores: Dict[str, float] = {}
    for h in hits:
        src = h.get("_source", {}) or {}
        pid = src.get("doc_id") or src.get("problem_id") or h.get("_id")
        if pid is None:
            continue
        pid = str(pid)
        ids.append(pid)
        if h.get("_score") is not None:
            try:
                scores[pid] = float(h["_score"])
            except Exception:
                pass

    # 去重保持顺序
    seen = set()
    dedup_ids: List[str] = []
    for pid in ids:
        if pid in seen:
            continue
        seen.add(pid)
        dedup_ids.append(pid)

    # mget details（并转成统一结构：ProblemDetails.model_dump）
    mget = agent.opensearch_client.init_mget()
    details: List[Dict[str, Any]] = []
    if dedup_ids:
        resp_mget = await mget(body={"ids": dedup_ids})
        for doc in (resp_mget or {}).get("docs", []) if resp_mget is not None else []:
            if not doc.get("found"):
                continue
            src = doc.get("_source", {}) or {}
            try:
                details.append(prompt.ProblemDetails.from_dict(src).model_dump())
            except Exception:
                # 保底：至少把原始 source 带回
                details.append(src)

    # 按检索顺序组织 + 附上 score
    details_by_id: Dict[str, Dict[str, Any]] = {}
    for d in details:
        pid = d.get("doc_id") or d.get("problem_id")
        if pid is None:
            continue
        details_by_id[str(pid)] = d

    ordered: List[Dict[str, Any]] = []
    for pid in dedup_ids:
        d = details_by_id.get(pid)
        if not d:
            continue
        dd = dict(d)
        if pid in scores:
            dd["retrieval_score"] = scores[pid]
        ordered.append(dd)

    return {
        "query": query,
        "variations": variations,
        "page": page,
        "count": count,
        "hit_count": len(dedup_ids),
        "problems": ordered,
    }


def _safe_parse_json_text(s: str) -> Any:
    try:
        return json.loads(s)
    except Exception:
        return {"raw": s}


async def process_one_problem(
    *,
    problems: List[Dict[str, Any]],
    problem_id: int,
    mixcall_url: str,
    auth_token: str,
    topn: int,
    llm_temperature: float,
    k: int,
    language: str,
    include_content: bool,
    mixcall_page: int,
    mixcall_page_size: int,
    text_max_chars: int,
    qa_count: int,
    qa_page: int,
    qa_max_variations: int,
    write_per_id_files: bool,
) -> Dict[str, Any]:
    p = get_problem_by_id(problems, problem_id)

    thumbnail = str(p.get("thumbnail", "")).strip()
    problem_text = str(p.get("problem", "")).strip()
    tool_name = str(p.get("tool_name", "")).strip()
    tool_unique_key = str(p.get("tool_unique_key", "")).strip()
    if not problem_text:
        raise RuntimeError(f"id={problem_id} 的 problem 为空")

    keywords, raw_llm = llm_extract_keywords_with_weights(
        problem=problem_text,
        tool_name=tool_name,
        tool_unique_key=tool_unique_key,
        topn=topn,
        temperature=llm_temperature,
    )
    processed_keywords = processed_keywords_from_weights(keywords)

    text_for_recall = truncate_text(problem_text, text_max_chars)
    headers = {"Content-Type": "application/json", "Authorization": auth_token}
    payload = {
        "text": text_for_recall,
        "keywords": keywords,
        "k": k,
        "language": language,
        "include_content": bool(include_content),
        "page": mixcall_page,
        "page_size": mixcall_page_size,
    }
    resp_bytes = mixcall_post_json(mixcall_url, payload, headers)
    resp_text = resp_bytes.decode("utf-8", errors="replace")
    mixcall_obj = _safe_parse_json_text(resp_text)

    # 用 processed_keywords 做 variations（可再截断到 qa_max_variations）
    variations = processed_keywords[: max(0, int(qa_max_variations))] if qa_max_variations > 0 else processed_keywords
    query = variations[0] if variations else (processed_keywords[0] if processed_keywords else truncate_text(problem_text, 120))
    qa = await retrieve_qa_by_variations(query=query, variations=variations, count=int(qa_count), page=int(qa_page))

    if write_per_id_files:
        keywords_path = f"/Users/dp/project/keywords_{problem_id}.json"
        write_json(
            keywords_path,
            {
                "id": problem_id,
                "text": text_for_recall,
                "keywords": keywords,
                "processed_keywords": processed_keywords,
                "raw_llm": raw_llm,
            },
        )

        mixcall_path = f"/Users/dp/project/mixcall_response_{problem_id}.json"
        write_json(mixcall_path, mixcall_obj)

        qa_path = f"/Users/dp/project/retrieved_qa_{problem_id}.json"
        write_json(qa_path, qa)

    return {
        "problem": {
            "id": problem_id,
            "tool_name": tool_name,
            "tool_unique_key": tool_unique_key,
            "thumbnail": thumbnail,
            "problem": problem_text,
        },
        "keywords": {
            "keywords_with_weights": keywords,
            "processed_keywords": processed_keywords,
            "raw_llm": raw_llm,
        },
        "mixcall": {
            "url": mixcall_url,
            "payload": payload,
            "response": mixcall_obj,
        },
        "qa_retrieval": qa,
    }


def main() -> int:
    # 延迟 import：避免未装 python-dotenv 时影响其它功能
    from dotenv import load_dotenv  # type: ignore

    load_dotenv()

    parser = argparse.ArgumentParser(description="按 problem id（可批量）生成 keywords，调用 mixcall，并检索问答对后汇总输出")
    g = parser.add_mutually_exclusive_group(required=True)
    g.add_argument("--id", type=int, help="单个 problem id（例如 2275）")
    g.add_argument("--ids", nargs="+", type=int, help="多个 problem id（例如 --ids 2275 2276）")
    g.add_argument("--all", action="store_true", help="处理 problems-file 里的所有题目")
    parser.add_argument("--problems-file", default=DEFAULT_PROBLEMS_FILE)
    parser.add_argument("--mixcall-url", default=DEFAULT_MIXCALL_URL)
    parser.add_argument("--topn", type=int, default=4, help="抽取关键词数量上限（默认 4，避免 OpenSearch 子句过多）")
    parser.add_argument("--llm-temperature", type=float, default=0.0)
    parser.add_argument("--k", type=int, default=200)
    parser.add_argument("--language", default="zh-CN", help="检索语言：en 或 zh-CN 等")
    parser.add_argument("--include-content", action="store_true", help="是否让接口返回正文内容")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--page-size", type=int, default=10)
    parser.add_argument("--text-max-chars", type=int, default=1200, help="mixcall 的 text 最大字符数（默认 1200）")
    parser.add_argument("--qa-count", type=int, default=30, help="每个问题检索多少条问答对（默认 30）")
    parser.add_argument("--qa-page", type=int, default=1, help="问答对检索页码（默认 1）")
    parser.add_argument("--qa-max-variations", type=int, default=20, help="用于问答检索的 variations 最多多少条（默认 20）")
    parser.add_argument("--out-json", default=DEFAULT_OUT_JSON, help="汇总输出 JSON（按 id 划分）")
    parser.add_argument("--no-per-id-files", action="store_true", help="不生成 keywords_/mixcall_response_/retrieved_qa_ 的单题文件")
    args = parser.parse_args()

    auth_token = os.getenv("LITERATURE_API_AUTH_TOKEN", "").strip()
    if not auth_token:
        raise SystemExit("缺少环境变量 LITERATURE_API_AUTH_TOKEN（用于 mixcall 鉴权）")

    problems = read_json(args.problems_file)
    if not isinstance(problems, list):
        raise SystemExit(f"problems-file 不是 list：{args.problems_file}")

    if args.all:
        ids = []
        for p in problems:
            try:
                ids.append(int(p.get("id")))
            except Exception:
                continue
    elif args.ids:
        ids = [int(x) for x in args.ids]
    else:
        ids = [int(args.id)]

    ids = sorted(set(ids))
    if not ids:
        raise SystemExit("未解析到任何 problem id")

    async def _run_all() -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        for pid in ids:
            try:
                out[str(pid)] = await process_one_problem(
                    problems=problems,
                    problem_id=int(pid),
                    mixcall_url=str(args.mixcall_url),
                    auth_token=auth_token,
                    topn=int(args.topn),
                    llm_temperature=float(args.llm_temperature),
                    k=int(args.k),
                    language=str(args.language),
                    include_content=bool(args.include_content),
                    mixcall_page=int(args.page),
                    mixcall_page_size=int(args.page_size),
                    text_max_chars=int(args.text_max_chars),
                    qa_count=int(args.qa_count),
                    qa_page=int(args.qa_page),
                    qa_max_variations=int(args.qa_max_variations),
                    write_per_id_files=not bool(args.no_per_id_files),
                )
            except Exception as e:
                out[str(pid)] = {"error": str(e)}
        return out

    combined = {
        "meta": {
            "problems_file": args.problems_file,
            "mixcall_url": args.mixcall_url,
            "include_content": bool(args.include_content),
            "language": args.language,
            "ids": ids,
            "qa": {"count": int(args.qa_count), "page": int(args.qa_page), "max_variations": int(args.qa_max_variations)},
        },
        "by_id": asyncio.run(_run_all()),
    }

    write_json(str(args.out_json), combined)
    print(f"已生成：{args.out_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

