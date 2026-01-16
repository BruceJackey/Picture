#!/usr/bin/env python3
"""
对 mixcall_qa_by_problem_ids.json 里的“QA 检索结果 + mixcall 片段”用大模型做二次相关度打分（1-10），筛出真正相关的信息。

背景：
- 原始 mixcall / QA 的分数来自向量检索，相对不稳定或与“题目真正需求”不完全一致
- 这里用 LLM 基于 thumbnail+problem 对候选内容重新打分，输出更可用的参考材料集合

输入（默认）：
  /Users/dp/project/mixcall_qa_by_problem_ids.json

输出（默认）：
  /Users/dp/project/mixcall_qa_by_problem_ids_reranked.json

环境变量（建议写入 .env）：
  - LITELLM_PROXY_API_BASE
  - LITELLM_PROXY_API_KEY
可选：
  - LITELLM_RERANK_MODEL  (默认: gemini-2.5-pro)

说明：
- 本脚本不会修改原 JSON 的结构；只会在每个 problem entry 下新增 llm_rerank 字段，包含打分、筛选后的结果与统计信息
"""

from __future__ import annotations

import argparse
import json
import os
import re
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from dotenv import load_dotenv


DEFAULT_IN = "/Users/dp/project/mixcall_qa_by_problem_ids.json"
DEFAULT_OUT = "/Users/dp/project/mixcall_qa_by_problem_ids_reranked.json"


def read_json(path: str) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: str, obj: Any) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def _truncate(s: str, n: int) -> str:
    s = (s or "").strip()
    if n <= 0 or len(s) <= n:
        return s
    return s[: n - 3] + "..."


def extract_json_object(text: str) -> Dict[str, Any]:
    text = (text or "").strip()
    try:
        return json.loads(text)
    except Exception:
        pass
    m = re.search(r"\{[\s\S]*\}", text)
    if not m:
        raise ValueError(f"模型输出不是 JSON：{text[:2000]}")
    return json.loads(m.group(0))


@dataclass
class Candidate:
    cid: str
    kind: str  # "mixcall" | "qa"
    text: str
    meta: Dict[str, Any]


def collect_mixcall_candidates(entry: Dict[str, Any], max_items: int, max_chars: int) -> List[Candidate]:
    """
    从 entry.mixcall.response 抽取候选文本（优先 contents 片段，其次 main_content）。
    """
    out: List[Candidate] = []
    mixcall = entry.get("mixcall")
    resp = mixcall.get("response") if isinstance(mixcall, dict) else None
    data = resp.get("data") if isinstance(resp, dict) else None
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return out

    for it in items:
        if max_items > 0 and len(out) >= max_items:
            break
        if not isinstance(it, dict):
            continue

        article_id = it.get("article_id", "")
        article_name = it.get("article_name", "") or it.get("title", "")
        avg_score = it.get("average_score", None)

        # 优先：片段 contents
        contents = it.get("contents")
        if isinstance(contents, list) and contents:
            for idx, c in enumerate(contents):
                if max_items > 0 and len(out) >= max_items:
                    break
                if not isinstance(c, dict):
                    continue
                content = c.get("content")
                if not isinstance(content, str) or not content.strip():
                    continue
                cid = f"mixcall:{article_id}:{idx}"
                out.append(
                    Candidate(
                        cid=cid,
                        kind="mixcall",
                        text=_truncate(content, max_chars),
                        meta={
                            "article_id": article_id,
                            "article_name": article_name,
                            "average_score": avg_score,
                            "original_score": c.get("score", None),
                        },
                    )
                )
            continue

        # 兜底：main_content
        main = it.get("main_content")
        if isinstance(main, str) and main.strip():
            cid = f"mixcall:{article_id}:main"
            out.append(
                Candidate(
                    cid=cid,
                    kind="mixcall",
                    text=_truncate(main, max_chars),
                    meta={
                        "article_id": article_id,
                        "article_name": article_name,
                        "average_score": avg_score,
                        "original_score": it.get("score", None),
                    },
                )
            )

    return out


def collect_qa_candidates(entry: Dict[str, Any], max_items: int, max_chars: int) -> List[Candidate]:
    """
    从 entry.qa_retrieval.problems 抽取候选问答对。
    """
    out: List[Candidate] = []
    qa = entry.get("qa_retrieval")
    problems = qa.get("problems") if isinstance(qa, dict) else None
    if not isinstance(problems, list):
        return out

    for pr in problems:
        if max_items > 0 and len(out) >= max_items:
            break
        if not isinstance(pr, dict):
            continue
        pid = pr.get("problem_id", pr.get("id", ""))
        thumb = str(pr.get("thumbnail", "")).strip()
        prob = str(pr.get("problem", "")).strip()
        sols = pr.get("solutions")
        if isinstance(sols, dict):
            sol_text = (str(sols.get("solution", "")) + "\n" + str(sols.get("answer", ""))).strip()
        else:
            sol_text = str(sols or "").strip()

        # 让 LLM 判断相关性时，给“题干+简要答案”最有用
        text = "\n".join(
            [
                f"[thumbnail] {thumb}" if thumb else "",
                f"[problem] {prob}" if prob else "",
                f"[solutions] {_truncate(sol_text, max_chars)}" if sol_text else "",
            ]
        ).strip()
        if not text:
            continue

        cid = f"qa:{pid}"
        out.append(
            Candidate(
                cid=cid,
                kind="qa",
                text=_truncate(text, max_chars),
                meta={
                    "problem_id": pid,
                    "field_name": pr.get("field_name", ""),
                    "topic_name": pr.get("topic_name", ""),
                    "difficulty": pr.get("difficulty", ""),
                    "education_level": pr.get("education_level", ""),
                    "original_retrieval_score": pr.get("retrieval_score", None),
                },
            )
        )

    return out


def _chunks(xs: Sequence[Candidate], n: int) -> Iterable[List[Candidate]]:
    if n <= 0:
        yield list(xs)
        return
    buf: List[Candidate] = []
    for x in xs:
        buf.append(x)
        if len(buf) >= n:
            yield buf
            buf = []
    if buf:
        yield buf


def llm_rerank(
    *,
    model: str,
    api_base: str,
    api_key: str,
    temperature: float,
    query: Dict[str, Any],
    candidates: Sequence[Candidate],
    batch_size: int,
) -> Dict[str, int]:
    """
    返回 {cid: score(1-10)}。
    """
    from openai import OpenAI  # type: ignore

    client = OpenAI(api_key=api_key, base_url=api_base)

    system = (
        "你是一个信息检索重排（re-ranking）助手。"
        "给定一个用户问题（thumbnail+problem）以及若干候选材料（来自 QA 问答对 / 百科片段），"
        "你需要给每条候选材料打一个相关度分值（1-10，整数）。\n\n"
        "打分标准：\n"
        "- 10：几乎直接可用于解决该题/指导使用工具完成该题\n"
        "- 7-9：高度相关，提供关键概念/步骤/参数/输出解释\n"
        "- 4-6：部分相关，但比较泛或只覆盖边缘信息\n"
        "- 1-3：弱相关或基本无关\n\n"
        "硬性要求：\n"
        "- 只输出严格 JSON，不要 markdown，不要解释文字。\n"
        "- 输出格式：{\"scores\": [{\"id\": \"...\", \"score\": 1-10}, ...]}。\n"
        "- 只给分，不要输出 rationale。\n"
    )

    out_scores: Dict[str, int] = {}

    for batch in _chunks(list(candidates), batch_size):
        payload = {
            "query": {
                "thumbnail": str(query.get("thumbnail", "")).strip(),
                "problem": str(query.get("problem", "")).strip(),
            },
            "candidates": [{"id": c.cid, "kind": c.kind, "text": c.text} for c in batch],
        }
        resp = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ],
            temperature=temperature,
        )
        text = resp.choices[0].message.content or ""
        obj = extract_json_object(text)
        scores = obj.get("scores")
        if not isinstance(scores, list):
            raise ValueError(f"模型输出缺少 scores list：{text[:2000]}")
        for it in scores:
            if not isinstance(it, dict):
                continue
            cid = str(it.get("id", "")).strip()
            if not cid:
                continue
            try:
                sc = int(it.get("score"))
            except Exception:
                continue
            sc = max(1, min(10, sc))
            out_scores[cid] = sc

    return out_scores


def main() -> int:
    load_dotenv()

    parser = argparse.ArgumentParser(description="LLM rerank for mixcall_qa_by_problem_ids.json")
    parser.add_argument("--in", dest="in_path", default=DEFAULT_IN)
    parser.add_argument("--out", dest="out_path", default=DEFAULT_OUT)
    parser.add_argument("--ids", nargs="*", type=int, default=None, help="只处理指定的 problem id（可不填）")
    parser.add_argument("--min-score", type=int, default=7, help="筛选阈值（1-10）")
    parser.add_argument("--mixcall-max", type=int, default=20, help="每题最多取多少条 mixcall 候选")
    parser.add_argument("--qa-max", type=int, default=20, help="每题最多取多少条 QA 候选")
    parser.add_argument("--max-chars", type=int, default=1800, help="每条候选文本最多字符数（防止 token 过大）")
    parser.add_argument("--batch-size", type=int, default=8, help="每次请求包含的候选条数（越大越省请求但更容易超 token）")
    parser.add_argument("--temperature", type=float, default=0.0, help="重排建议用低温度")
    args = parser.parse_args()

    api_base = os.getenv("LITELLM_PROXY_API_BASE", "").strip()
    api_key = os.getenv("LITELLM_PROXY_API_KEY", "").strip()
    model = os.getenv("LITELLM_RERANK_MODEL", "gemini-2.5-pro").strip()
    if not api_base or not api_key:
        raise SystemExit("缺少环境变量 LITELLM_PROXY_API_BASE / LITELLM_PROXY_API_KEY（用于调用大模型）")

    bundle = read_json(args.in_path)
    by_id = bundle.get("by_id") if isinstance(bundle, dict) else None
    if not isinstance(by_id, dict):
        raise SystemExit("输入 JSON 结构不符合预期：缺少 by_id dict")

    ids_filter: Optional[set[str]] = None
    if args.ids:
        ids_filter = set(str(int(x)) for x in args.ids)

    min_score = max(1, min(10, int(args.min_score)))

    processed = 0
    for pid_str, entry in by_id.items():
        if ids_filter is not None and pid_str not in ids_filter:
            continue
        if not isinstance(entry, dict):
            continue
        p = entry.get("problem")
        if not isinstance(p, dict):
            continue

        query = {"thumbnail": p.get("thumbnail", ""), "problem": p.get("problem", "")}

        mixcall_cands = collect_mixcall_candidates(entry, max_items=int(args.mixcall_max), max_chars=int(args.max_chars))
        qa_cands = collect_qa_candidates(entry, max_items=int(args.qa_max), max_chars=int(args.max_chars))
        all_cands = mixcall_cands + qa_cands

        scores = llm_rerank(
            model=model,
            api_base=api_base,
            api_key=api_key,
            temperature=float(args.temperature),
            query=query,
            candidates=all_cands,
            batch_size=int(args.batch_size),
        )

        def _decorate(c: Candidate) -> Dict[str, Any]:
            return {
                "id": c.cid,
                "kind": c.kind,
                "llm_relevance_score": scores.get(c.cid, None),
                "text": c.text,
                "meta": c.meta,
            }

        mixcall_scored = [_decorate(c) for c in mixcall_cands]
        qa_scored = [_decorate(c) for c in qa_cands]

        mixcall_kept = [x for x in mixcall_scored if isinstance(x.get("llm_relevance_score"), int) and x["llm_relevance_score"] >= min_score]
        qa_kept = [x for x in qa_scored if isinstance(x.get("llm_relevance_score"), int) and x["llm_relevance_score"] >= min_score]

        # 排序：高分优先
        mixcall_kept.sort(key=lambda x: int(x.get("llm_relevance_score") or 0), reverse=True)
        qa_kept.sort(key=lambda x: int(x.get("llm_relevance_score") or 0), reverse=True)

        entry["llm_rerank"] = {
            "model": model,
            "min_score": min_score,
            "mixcall": {
                "candidates_total": len(mixcall_scored),
                "kept": mixcall_kept,
            },
            "qa": {
                "candidates_total": len(qa_scored),
                "kept": qa_kept,
            },
        }

        processed += 1
        print(f"[{pid_str}] mixcall kept {len(mixcall_kept)}/{len(mixcall_scored)}, qa kept {len(qa_kept)}/{len(qa_scored)}")

    bundle["meta"] = dict(bundle.get("meta") or {})
    bundle["meta"]["llm_rerank"] = {
        "model": model,
        "min_score": min_score,
        "processed_problems": processed,
        "in_path": args.in_path,
    }

    write_json(args.out_path, bundle)
    print(f"已写出：{args.out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

