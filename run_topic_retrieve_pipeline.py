"""

两种用法（向后兼容 + 新的“按 queries 取问答对”模式）：

【A. 新模式：按 queries 直接检索问答对（推荐）】
  - 不使用 fallback
  - 默认不调用大模型生成 variations（只用原 query 本身进行检索）
  - 输出每个 query 命中的题目详情（包含 problem + solutions）

示例：
  python run_topic_retrieve_pipeline.py \\
    --queries "electric dipole moment" "density matrix" \\
    --count 30 \\
    --out-json "/Users/dp/project/retrieved_qa.json"

如需让 LLM 为每个 query 生成 variations，提高召回：
  python run_topic_retrieve_pipeline.py \\
    --queries "electric dipole moment" \\
    --llm-variations \\
    --temperature 0 \\
    --out-json "/Users/dp/project/retrieved_qa.json"

【B. 旧模式：运行 topic_retrieve_pipeline（全流程）】
  - 不使用 fallback（与原仓库一致：topic_problems 为空则直接结束）
  - 仍会进行 LLM 选题并 mget 补全详情
  - 输出 selected_problems.json（目录结构：out_dir/field/topic/selected_problems.json）

示例：
  python run_topic_retrieve_pipeline.py \\
    --field "Computational Physics Graduate" \\
    --topic "Bessel function small argument behavior" \\
    --level graduate \\
    --out-dir "/Users/dp/project/output_selected_problems" \\
    --temperature 0
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import difflib
from typing import Any, Dict, Iterable, List, Optional


VENDOR_ROOT = "/Users/dp/project/vendor"
if VENDOR_ROOT not in sys.path:
    sys.path.insert(0, VENDOR_ROOT)


def _sanitize(name: str) -> str:
    return (name or "").replace(" ", "_")


def _dedup_keep_order(items: Iterable[str]) -> List[str]:
    seen = set()
    out: List[str] = []
    for it in items:
        if it in seen:
            continue
        seen.add(it)
        out.append(it)
    return out


def _topk_similar_variations(original: str, variations: List[str], k: int) -> List[str]:
    """
    从 variations 中挑选与 original 最相近的 k 个（并保证 original 本身在结果中）。
    相似度使用标准库 difflib.SequenceMatcher（无需额外依赖）。
    """
    original = (original or "").strip()
    cleaned = [str(v).strip() for v in (variations or []) if str(v).strip()]

    # 保证 original 一定参与排序 & 输出
    if original:
        cleaned.append(original)

    cleaned = _dedup_keep_order(cleaned)
    if not original or k <= 0:
        return cleaned[: max(k, 0)]

    scored: List[tuple[float, int, str]] = []
    for idx, v in enumerate(cleaned):
        # 1.0 表示完全相同
        score = difflib.SequenceMatcher(None, original.lower(), v.lower()).ratio()
        scored.append((score, idx, v))

    scored.sort(key=lambda t: (-t[0], t[1]))
    top = [v for _, _, v in scored[:k]]

    # 再次确保 original 在 top（极端情况下 k 很小）
    if original not in top:
        if top:
            top[-1] = original
        else:
            top = [original]
    return _dedup_keep_order(top)


def _read_queries_file(path: str) -> List[str]:
    """
    支持：
    - JSON：["q1", "q2"] 或 {"queries": ["q1", "q2"]}
    - 纯文本：每行一个 query
    """
    with open(path, "r", encoding="utf-8") as f:
        raw = f.read().strip()
    if not raw:
        return []
    # 先尝试 JSON
    try:
        obj = json.loads(raw)
        if isinstance(obj, list):
            return [str(x) for x in obj]
        if isinstance(obj, dict) and isinstance(obj.get("queries"), list):
            return [str(x) for x in obj["queries"]]
    except Exception:
        pass
    # 退化为按行解析
    return [line.strip() for line in raw.splitlines() if line.strip()]


async def _mget_problem_details(agent: Any, problem_ids: List[str], chunk_size: int = 200) -> List[Dict[str, Any]]:
    """
    调用 OpenSearch mget，返回 ProblemDetails.model_dump() 列表。
    """
    from article_writer.agents.prompts import prompt

    out: List[Dict[str, Any]] = []
    if not problem_ids:
        return out

    mget = agent.opensearch_client.init_mget()
    for i in range(0, len(problem_ids), chunk_size):
        chunk = problem_ids[i : i + chunk_size]
        resp = await mget(body={"ids": chunk})
        if resp is None:
            continue
        for doc in resp.get("docs", []):
            if not doc.get("found"):
                continue
            out.append(prompt.ProblemDetails.from_dict(doc["_source"]).model_dump())
    return out


async def _run_queries_mode(
    *,
    queries: List[str],
    out_json: str,
    count: int,
    page: int,
    llm_variations: bool,
    max_variations: int,
    temperature: Optional[float],
):
    from article_writer.agents.retriever_agent import RetrieverAgent

    agent = RetrieverAgent()
    if llm_variations and temperature is not None:
        agent.model_kwargs = {"temperature": temperature}

    search = agent.opensearch_client.init_search()

    results: List[Dict[str, Any]] = []
    for q in queries:
        q = (q or "").strip()
        if not q:
            continue

        # 默认：不调用 LLM，variations 只包含原 query
        variations: List[str] = [q]
        variations_debug: Dict[str, Any] = {"used_llm": False, "variations": variations}
        if llm_variations:
            _, _, variations_out = await agent.construct_query_variations({"queries": [q]})
            if variations_out is not None and variations_out.query_variations:
                variations = variations_out.query_variations[0].variations or [q]
                variations = _topk_similar_variations(q, variations, max_variations)
                variations_debug = {"used_llm": True, "variations": variations}

        resp = await search(
            q,
            variations,
            ["problem", "solutions", "problem_thumbnail"],
            [],  # 不排除任何字段（更通用）
            page,
            count,
        )
        hits = (resp or {}).get("hits", {}).get("hits", []) if resp is not None else []

        hit_scores: Dict[str, float] = {}
        hit_sources: List[Dict[str, Any]] = []
        ids: List[str] = []
        for h in hits:
            src = h.get("_source", {}) or {}
            pid = src.get("doc_id") or src.get("problem_id") or h.get("_id")
            if pid is None:
                continue
            pid = str(pid)
            ids.append(pid)
            if h.get("_score") is not None:
                try:
                    hit_scores[pid] = float(h["_score"])
                except Exception:
                    pass
            hit_sources.append(src)

        ids = _dedup_keep_order(ids)
        details = await _mget_problem_details(agent, ids)

        # 按检索顺序附加 score
        details_by_id = {str(d.get("problem_id")): d for d in details}
        ordered_details: List[Dict[str, Any]] = []
        for pid in ids:
            d = details_by_id.get(pid)
            if not d:
                continue
            d = dict(d)
            if pid in hit_scores:
                d["retrieval_score"] = hit_scores[pid]
            ordered_details.append(d)

        results.append(
            {
                "query": q,
                "variations": variations_debug,
                "page": page,
                "count": count,
                "hit_count": len(ids),
                "problems": ordered_details,
            }
        )

    with open(out_json, "w", encoding="utf-8") as f:
        f.write(json.dumps({"mode": "queries", "results": results}, ensure_ascii=False, indent=2))


async def _run_topic_pipeline_mode(
    field_name: str,
    topic_name: str,
    education_level: str,
    out_dir: str,
    temperature: Optional[float],
):
    # 直接使用原仓库的 RetrieverAgent 和各 step 方法（不使用 fallback，保持原仓库行为）
    from article_writer.agents.retriever_agent import RetrieverAgent
    from article_writer.agents.prompts import prompt
    from article_writer.utils.xml_utils import xml_to_dict_with_root

    agent = RetrieverAgent()
    if temperature is not None:
        agent.model_kwargs = {"temperature": temperature}

    # 输出路径：out_dir/field/topic/selected_problems.json（与原 pipeline 的文件组织一致）
    field_folder = os.path.join(out_dir, _sanitize(field_name))
    topic_folder = os.path.join(field_folder, topic_name.replace(" ", "_"))
    os.makedirs(topic_folder, exist_ok=True)

    out_json = os.path.join(topic_folder, "selected_problems.json")
    if os.path.exists(out_json):
        return

    # step 1: construct query variations
    _, _, variations_out = await agent.construct_query_variations({"queries": [topic_name]})
    variations = None
    if variations_out is not None:
        variations = variations_out.query_variations[0].variations

    # step 2: retrieve problems
    topic_problems = await agent.topic_problems(topic_name)
    if not topic_problems:
        print("No topic problems found for topic:", topic_name)
        return

    cross_field_problems = []
    if variations is not None:
        cross_field_problems = await agent.relevant_problems(topic_name, variations)

    # step 3: select problems (LLM)
    inputs = prompt.SelectProblemsInput(
        field_name=field_name,
        topic_name=topic_name,
        education_level=education_level,
        topic_problems=topic_problems,
        cross_field_problems=cross_field_problems,
    ).model_dump()
    _, _, selected_problems_xml = await agent.select_problems(inputs, prompt.SELECT_PROBLEMS_PROMPT_v2)
    selected_problems_dict = xml_to_dict_with_root(selected_problems_xml)["topic_plan"]

    # step 4: mget details
    selected_problems_dict = await agent.get_problem_details(selected_problems_dict)

    with open(out_json, "w", encoding="utf-8") as f:
        f.write(json.dumps(selected_problems_dict, ensure_ascii=False, indent=4))


def main() -> int:
    parser = argparse.ArgumentParser(description="按 queries 检索问答对，或运行旧的 topic pipeline（无 fallback）")

    # 新模式（queries → Q&A）
    parser.add_argument("--queries", nargs="+", default=None, help="一个或多个 query（空格分隔）")
    parser.add_argument("--queries-file", default=None, help="从文件读取 queries（JSON 或每行一个 query）")
    parser.add_argument("--out-json", default=None, help="queries 模式输出 JSON 路径（例如 /path/retrieved_qa.json）")
    parser.add_argument("--count", type=int, default=20, help="每个 query 返回多少条（默认 20）")
    parser.add_argument("--page", type=int, default=1, help="分页页码（默认 1）")
    parser.add_argument("--llm-variations", action="store_true", help="可选：用 LLM 为每个 query 生成 variations")
    parser.add_argument("--max-variations", type=int, default=5, help="LLM variations 最多保留多少条（默认 5）")

    # 旧模式（topic pipeline，全流程）
    parser.add_argument("--field", default=None, help="field_name（领域名，旧模式）")
    parser.add_argument("--topic", default=None, help="topic_name（关键词/知识点，旧模式）")
    parser.add_argument("--level", default=None, help="education_level（例如 graduate / high_school，旧模式）")
    parser.add_argument("--out-dir", default=None, help="输出根目录（旧模式）")

    # 通用参数
    parser.add_argument("--temperature", type=float, default=None, help="可选：LLM temperature（建议 0）")
    args = parser.parse_args()

    # 优先判断 queries 模式
    queries: List[str] = []
    if args.queries_file:
        queries.extend(_read_queries_file(args.queries_file))
    if args.queries:
        queries.extend([str(q) for q in args.queries])
    queries = [q.strip() for q in queries if str(q).strip()]
    queries = _dedup_keep_order(queries)

    if queries:
        if not args.out_json:
            raise SystemExit("使用 --queries/--queries-file 时，必须同时提供 --out-json")
        asyncio.run(
            _run_queries_mode(
                queries=queries,
                out_json=args.out_json,
                count=int(args.count),
                page=int(args.page),
                llm_variations=bool(args.llm_variations),
                max_variations=int(args.max_variations),
                temperature=args.temperature,
            )
        )
        return 0

    # 否则走旧模式
    if not (args.field and args.topic and args.level and args.out_dir):
        raise SystemExit("请提供 --queries/--queries-file + --out-json（新模式），或提供 --field/--topic/--level/--out-dir（旧模式）")

    os.makedirs(args.out_dir, exist_ok=True)
    asyncio.run(_run_topic_pipeline_mode(args.field, args.topic, args.level, args.out_dir, args.temperature))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

