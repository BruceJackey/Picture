#!/usr/bin/env python3
"""
工具 Tutorial - Step 1：从问题集生成基础知识学习 Jupyter Notebook

目标：
从 mixcall_qa_by_problem_ids_reranked.json 读取同一类工具的问题集，
使用 LLM rerank 后的高相关材料（mixcall + QA），生成基础知识学习 Notebook。

运行示例：
  python3 /Users/dp/project/Tutorial.py \
    --bundle-json /Users/dp/project/mixcall_qa_by_problem_ids_reranked.json \
    --llm-rerank-min-score 8 \
    --out-ipynb /Users/dp/project/Tutorial_step1_bundle_pyscf_pyscf_reranked8.ipynb

依赖环境变量（建议写入 .env）：
  - LITELLM_PROXY_API_BASE
  - LITELLM_PROXY_API_KEY
可选：
  - LITELLM_MODEL（默认 gemini-2.5-pro）
"""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from dotenv import load_dotenv


DEFAULT_BUNDLE_JSON = "/Users/dp/project/mixcall_qa_by_problem_ids_reranked.json"


def _truncate(s: str, max_chars: int) -> str:
    s = (s or "").strip()
    if max_chars <= 0:
        return s
    return s if len(s) <= max_chars else s[: max_chars - 3] + "..."


def read_json(path: str) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_ipynb(path: str, nb: Dict[str, Any]) -> None:
    Path(path).write_text(json.dumps(nb, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _make_notebook(cells: List[Dict[str, Any]], title: str) -> Dict[str, Any]:
    """
    生成最小可用的 .ipynb JSON（nbformat v4）。
    cells: [{"cell_type": "markdown"|"code", "source": "..."}, ...]
    """
    nb_cells: List[Dict[str, Any]] = []
    for c in cells:
        ctype = str(c.get("cell_type", "")).strip()
        src = c.get("source", "")
        if src is None:
            src = ""
        if not isinstance(src, str):
            src = json.dumps(src, ensure_ascii=False)

        if ctype not in ("markdown", "code"):
            ctype = "markdown"

        cell: Dict[str, Any] = {"cell_type": ctype, "metadata": {}, "source": src}
        if ctype == "code":
            cell["execution_count"] = None
            cell["outputs"] = []
        nb_cells.append(cell)

    return {
        "cells": nb_cells,
        "metadata": {
            "title": title,
            "language_info": {"name": "python"},
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }


def extract_json_object(text: str) -> Dict[str, Any]:
    text = (text or "").strip()
    try:
        return json.loads(text)
    except Exception:
        pass
    m = re.search(r"\{[\s\S]*\}", text)
    if not m:
        raise ValueError(f"模型输出不是 JSON：{text[:2000]}")
    raw = m.group(0)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        # 常见失败原因：
        # - LaTeX 反斜杠（如 \mu）出现在 JSON 字符串中但未转义为 \\mu
        # - JSON 字符串中出现了未转义的真实换行/制表符
        # 这里做一个"尽量保守"的清洗：仅在字符串内部修复非法转义与控制字符。
        def _sanitize_json_like(s: str) -> str:
            out_chars: List[str] = []
            in_str = False
            escape = False
            i = 0
            while i < len(s):
                ch = s[i]
                if not in_str:
                    if ch == '"':
                        in_str = True
                        out_chars.append(ch)
                    else:
                        out_chars.append(ch)
                    i += 1
                    continue

                # in_str == True
                if escape:
                    # ch 是反斜杠后的字符
                    if ch in ['"', "\\", "/", "b", "f", "n", "r", "t"]:
                        out_chars.append(ch)
                        escape = False
                        i += 1
                        continue
                    if ch == "u":
                        # \uXXXX：如果后面不足4位或不是十六进制，退化为普通字符
                        if i + 4 < len(s) and re.match(r"[0-9a-fA-F]{4}", s[i + 1 : i + 5] or ""):
                            out_chars.append("u")
                            out_chars.append(s[i + 1 : i + 5])
                            i += 5
                            escape = False
                            continue
                        # 非法 \u：把反斜杠当作普通字符
                        out_chars.append("\\u")
                        escape = False
                        i += 1
                        continue

                    # 非法转义：把反斜杠补成 \\ ，并保留当前字符
                    out_chars.append("\\\\")
                    out_chars.append(ch)
                    escape = False
                    i += 1
                    continue

                # 未处于 escape 状态
                if ch == "\\":
                    out_chars.append("\\")
                    escape = True
                    i += 1
                    continue
                if ch == '"':
                    in_str = False
                    out_chars.append(ch)
                    i += 1
                    continue

                # JSON 字符串内不允许真实换行/回车/制表符，转成转义形式
                if ch == "\n":
                    out_chars.append("\\n")
                    i += 1
                    continue
                if ch == "\r":
                    out_chars.append("\\r")
                    i += 1
                    continue
                if ch == "\t":
                    out_chars.append("\\t")
                    i += 1
                    continue

                out_chars.append(ch)
                i += 1

            # 如果字符串以孤立反斜杠结尾，补一个反斜杠
            if escape:
                out_chars.append("\\\\")
            return "".join(out_chars)

        cleaned = _sanitize_json_like(raw)
        return json.loads(cleaned)


def _extract_tool_label_from_bundle(by_id: Dict[str, Any]) -> Dict[str, Any]:
    tool_keys = set()
    tool_names = set()
    for _pid, entry in (by_id or {}).items():
        p = entry.get("problem", {}) if isinstance(entry, dict) else {}
        if isinstance(p, dict):
            tkey = str(p.get("tool_unique_key", "")).strip()
            tname = str(p.get("tool_name", "")).strip()
            if tkey:
                tool_keys.add(tkey)
            if tname:
                tool_names.add(tname)
    return {
        "tool_unique_keys": sorted(tool_keys),
        "tool_names": sorted(tool_names),
    }


def _append_reference_links_module(cells: List[Dict[str, Any]], bundle: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    从 mixcall_qa_by_problem_ids_reranked.json 中为每个问题 id 挑选 LLM 评分最高的 article，
    生成参考链接并追加到 Notebook 末尾。
    """
    by_id = bundle.get("by_id") if isinstance(bundle, dict) else None
    if not isinstance(by_id, dict):
        return cells

    # 需求：
    # - 参考链接数量尽量 >= 问题数量
    # - 不排除多个问题命中同一篇文章；若已被选中过，尽量顺延到下一篇
    # - 过滤无效 article_id（如 0 / 空）
    refs: List[Dict[str, Any]] = []
    used_article_ids: set[int] = set()

    # 保持稳定顺序（按 pid 排序）
    pid_items = sorted([(str(k), v) for k, v in by_id.items()], key=lambda x: int(x[0]) if str(x[0]).isdigit() else x[0])

    def _iter_candidates(entry: Dict[str, Any]) -> List[Dict[str, Any]]:
        rr = entry.get("llm_rerank")
        if not isinstance(rr, dict):
            return []
        mix_block = rr.get("mixcall")
        kept = mix_block.get("kept") if isinstance(mix_block, dict) else None
        if not isinstance(kept, list):
            return []
        # 高分优先
        def _score(it: Dict[str, Any]) -> int:
            try:
                return int(it.get("llm_relevance_score") or 0)
            except Exception:
                return 0
        kept_sorted = [it for it in kept if isinstance(it, dict)]
        kept_sorted.sort(key=_score, reverse=True)
        return kept_sorted

    def _parse_article_id(it: Dict[str, Any]) -> Optional[int]:
        meta = it.get("meta", {}) if isinstance(it.get("meta"), dict) else {}
        article_id = meta.get("article_id")
        if article_id is None:
            return None
        try:
            aid = int(article_id)
        except Exception:
            return None
        if aid <= 0:
            return None
        return aid

    # 第一轮：尽量为每个问题挑唯一 article_id
    pending: List[Tuple[str, List[Dict[str, Any]]]] = []
    for pid_str, entry in pid_items:
        if not isinstance(entry, dict):
            continue
        cands = _iter_candidates(entry)
        pending.append((pid_str, cands))

        picked: Optional[Dict[str, Any]] = None
        picked_score = -1
        picked_aid: Optional[int] = None
        for it in cands:
            aid = _parse_article_id(it)
            if aid is None:
                continue
            if aid in used_article_ids:
                continue
            picked = it
            picked_aid = aid
            try:
                picked_score = int(it.get("llm_relevance_score") or 0)
            except Exception:
                picked_score = 0
            break

        if picked is None or picked_aid is None:
            continue

        used_article_ids.add(picked_aid)
        meta = picked.get("meta", {}) if isinstance(picked.get("meta"), dict) else {}
        article_name = str(meta.get("article_name", "")).strip()
        refs.append(
            {
                "problem_id": pid_str,
                "article_id": picked_aid,
                "article_name": article_name or f"Article {picked_aid}",
                "llm_relevance_score": picked_score,
            }
        )

    # 第二轮（补齐数量）：若某些问题没有选到唯一链接，则允许重复 article_id 兜底补齐
    picked_problem_ids = {r.get("problem_id") for r in refs}
    for pid_str, cands in pending:
        if pid_str in picked_problem_ids:
            continue
        picked: Optional[Dict[str, Any]] = None
        picked_score = -1
        picked_aid: Optional[int] = None
        for it in cands:
            aid = _parse_article_id(it)
            if aid is None:
                continue
            picked = it
            picked_aid = aid
            try:
                picked_score = int(it.get("llm_relevance_score") or 0)
            except Exception:
                picked_score = 0
            break
        if picked is None or picked_aid is None:
            continue
        meta = picked.get("meta", {}) if isinstance(picked.get("meta"), dict) else {}
        article_name = str(meta.get("article_name", "")).strip()
        refs.append(
            {
                "problem_id": pid_str,
                "article_id": picked_aid,
                "article_name": article_name or f"Article {picked_aid}",
                "llm_relevance_score": picked_score,
            }
        )

    if not refs:
        return cells

    # 生成 markdown cell（每个 problem 至少 1 条）
    lines: List[str] = ["## 参考链接\n"]
    # 稳定排序：按 pid
    refs.sort(key=lambda x: int(x.get("problem_id") or 0))
    for r in refs:
        pid = str(r.get("problem_id", "")).strip()
        aid = r.get("article_id", "")
        name = str(r.get("article_name", "")).strip()
        url = f"https://www.bohrium.com/sciencepedia/article/{aid}"
        prefix = f"Problem {pid}" if pid else "Problem"
        lines.append(f"- [{prefix}：{name}]({url})")

    cells = list(cells or [])
    cells.append({"cell_type": "markdown", "source": "\n".join(lines)})
    return cells


def _collect_bundle_refs_from_llm_rerank(
    *,
    bundle: Dict[str, Any],
    llm_min_score: int,
    mixcall_max_items_total: int,
    mixcall_max_chars_each: int,
    qa_max_problems_total: int,
    qa_max_problem_chars: int,
    qa_max_solution_chars: int,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]:
    """
    从 mixcall_qa_by_problem_ids_reranked.json 中抽取两类参考（来自 llm_rerank）：
    - wiki_refs：llm_rerank.mixcall.kept 里 llm_relevance_score >= llm_min_score 的片段
    - qa_refs：llm_rerank.qa.kept 里 llm_relevance_score >= llm_min_score 的问答对
    返回：(wiki_refs, qa_refs, stats)
    """
    by_id = bundle.get("by_id") if isinstance(bundle, dict) else None
    if not isinstance(by_id, dict):
        return [], [], {"error": "bundle.by_id 不是 dict"}

    llm_min_score = int(llm_min_score)
    if llm_min_score < 1:
        llm_min_score = 1
    if llm_min_score > 10:
        llm_min_score = 10

    wiki_refs: List[Dict[str, Any]] = []
    qa_refs: List[Dict[str, Any]] = []

    for pid_str, entry in by_id.items():
        if not isinstance(entry, dict):
            continue

        rr = entry.get("llm_rerank")
        if not isinstance(rr, dict):
            continue

        # 1) mixcall refs（来自 kept）
        mix_block = rr.get("mixcall")
        kept_mix = mix_block.get("kept") if isinstance(mix_block, dict) else None
        if isinstance(kept_mix, list) and kept_mix:
            for it in kept_mix:
                if mixcall_max_items_total > 0 and len(wiki_refs) >= mixcall_max_items_total:
                    break
                if not isinstance(it, dict):
                    continue
                s = it.get("llm_relevance_score", None)
                try:
                    s_i = int(s)
                except Exception:
                    continue
                if s_i < llm_min_score:
                    continue
                txt = str(it.get("text", "")).strip()
                if not txt:
                    continue
                wiki_refs.append(
                    {
                        "score": s_i,
                        "content": _truncate(txt, mixcall_max_chars_each),
                        "source_problem_id": pid_str,
                        "id": it.get("id", ""),
                        "meta": it.get("meta", {}),
                    }
                )

        # 2) qa refs（来自 kept）
        qa_block = rr.get("qa")
        kept_qa = qa_block.get("kept") if isinstance(qa_block, dict) else None
        if isinstance(kept_qa, list) and kept_qa:
            for it in kept_qa:
                if qa_max_problems_total > 0 and len(qa_refs) >= qa_max_problems_total:
                    break
                if not isinstance(it, dict):
                    continue
                s = it.get("llm_relevance_score", None)
                try:
                    s_i = int(s)
                except Exception:
                    continue
                if s_i < llm_min_score:
                    continue
                txt = str(it.get("text", "")).strip()
                if not txt:
                    continue
                meta = it.get("meta", {}) if isinstance(it.get("meta"), dict) else {}

                # text 已经包含 [thumbnail]/[problem]/[solutions]（来自 rerank 脚本），这里再做一次长度保护
                qa_refs.append(
                    {
                        "source_problem_id": pid_str,
                        "llm_relevance_score": s_i,
                        "id": it.get("id", ""),
                        "problem_id": str(meta.get("problem_id", "")),
                        "field_name": meta.get("field_name", ""),
                        "topic_name": meta.get("topic_name", ""),
                        "difficulty": meta.get("difficulty", ""),
                        "education_level": meta.get("education_level", ""),
                        "retrieval_score": meta.get("original_retrieval_score", None),
                        "thumbnail_problem_solutions": _truncate(txt, max(qa_max_problem_chars, 800)),
                        "solutions": _truncate(str(meta.get("solutions", "")), qa_max_solution_chars),
                        "meta": meta,
                    }
                )

        if mixcall_max_items_total > 0 and len(wiki_refs) >= mixcall_max_items_total:
            # wiki 达到全局上限后，仍允许继续收集 QA（更常用于写作）
            pass
        if qa_max_problems_total > 0 and len(qa_refs) >= qa_max_problems_total:
            break

    stats = {
        "wiki_refs": len(wiki_refs),
        "qa_refs": len(qa_refs),
        "llm_rerank_min_score": llm_min_score,
    }
    return wiki_refs, qa_refs, stats


def generate_step1_notebook_bundle_with_llm(
    *,
    tool_label: Dict[str, Any],
    problem_set: List[Dict[str, Any]],
    wiki_refs: List[Dict[str, Any]],
    qa_refs: List[Dict[str, Any]],
    model: str,
    api_base: str,
    api_key: str,
    temperature: float,
) -> Dict[str, Any]:
    """
    生成 Step1 的"基础知识学习"Notebook（以 Jupyter cells JSON 输出）。

    输出（JSON）：
      {"title": "...", "cells": [{"cell_type":"markdown|code","source":"..."}...]}
    """
    from openai import OpenAI  # type: ignore

    client = OpenAI(api_key=api_key, base_url=api_base)

    system = (
        "你是一个科研工具教程（Tutorial）作者。"
        "你现在要输出 Tutorial 的第 1 步：基础知识学习（用于配合后续第 2 步的代码 Notebook）。\n\n"
        "你会获得：\n"
        "- 一个问题集（多道题，每题有 id/thumbnail/problem）\n"
        "- 若干高相关参考材料（来自百科片段与问答对，已经过 LLM rerank，分值越高越相关）\n\n"
        "写作目标与约束：\n"
        "- 只做一件事：**根据问题集的 thumbnail+problem，提炼出这些问题同属的学科领域，根据这个学科领域加上获取的参考材料去介绍这个学科是什么，学科领域下的核心知识是什么，目的是让读者根据这个学科领域去判断是否是其所需的Tutorial。**。\n"
        "- 不要写跟工具相关的知识，这里只是为了介绍宏观概念和后面工具将要应用的场景和领域，如果为了方便理解可以适当的加入公式/规则、变量/单位等更深入的知识，其他情况不要加入。\n"
        "- 不要输出最终解题代码（留给 Step2）。\n"
        "- 语言：简体中文。\n\n"
        "输出格式硬性要求：\n"
        "- 只输出严格 JSON，不要 markdown，不要解释文字。\n"
        "- JSON 必须包含 title 和 cells 两个字段。\n"
        "- cells 是数组，每个元素为：{\"cell_type\":\"markdown\"|\"code\",\"source\":\"...\"}\n"
        "- Notebook 第一格必须是 markdown，内容以一级标题开头：# 基础知识学习\n"
        "- 第一格内容应包括：\n"
        "  (1) 一段简洁的宏观背景描述（2-4 句话），概括该学科领域是什么，用于解决什么问题\n"
        "  (2) 说明这个 Tutorial 适合哪些读者\n"
        "- 后续可以按二级标题组织内容，但应保持宏观层面，例如：\n"
        "  ## 应用领域\n"
        "  ## 理论知识(核心知识的概要介绍以及应用场景)\n"
        # "  ## 相关概念（仅宏观介绍，不深入细节）\n"
        "- 内容应简洁明了，帮助读者快速判断是否适合自己，而不是深入讲解技术细节。\n"
    )

    user_payload = {
        "task": "tutorial_step1_basic_knowledge_notebook_for_problem_set",
        "tool_label": tool_label,
        "problem_set": problem_set,
        "references": {
            "wiki": wiki_refs,
            "qa": qa_refs,
        },
        "output_contract": {
            "format": "json",
            "fields": {
                "title": "string",
                "cells": [{"cell_type": "markdown|code", "source": "string"}],
            },
        },
    }

    resp = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
        ],
        temperature=temperature,
    )
    text = resp.choices[0].message.content or ""
    return extract_json_object(text)


def main() -> int:
    load_dotenv()

    parser = argparse.ArgumentParser(description="Tutorial Step1: 从问题集生成背景介绍 Jupyter Notebook")
    parser.add_argument("--bundle-json", default=DEFAULT_BUNDLE_JSON, help="mixcall_qa_by_problem_ids_reranked.json 路径")
    parser.add_argument(
        "--llm-rerank-min-score",
        type=int,
        default=8,
        help="只取 llm_relevance_score>=该值的内容（1-10，默认 8）",
    )
    parser.add_argument("--mixcall-max-items-total", type=int, default=60, help="最多取多少条百科片段（全局）")
    parser.add_argument("--mixcall-max-chars-each", type=int, default=2500, help="每条百科片段最多字符数")
    parser.add_argument("--qa-max-problems-total", type=int, default=20, help="最多取多少道 QA 问题（全局）")
    parser.add_argument("--qa-max-problem-chars", type=int, default=2500, help="每道题 problem 最多字符数")
    parser.add_argument("--qa-max-solution-chars", type=int, default=2200, help="每道题 solutions 最多字符数")
    parser.add_argument("--out-ipynb", default=None, help="输出 Jupyter Notebook 路径（默认根据 tool_unique_key 自动命名）")
    parser.add_argument("--temperature", type=float, default=0.2, help="大模型写作温度")
    args = parser.parse_args()

    api_base = os.getenv("LITELLM_PROXY_API_BASE", "").strip()
    api_key = os.getenv("LITELLM_PROXY_API_KEY", "").strip()
    model = os.getenv("LITELLM_MODEL", "gemini-2.5-pro").strip()
    if not api_base or not api_key:
        raise SystemExit("缺少环境变量 LITELLM_PROXY_API_BASE / LITELLM_PROXY_API_KEY（用于调用大模型）")

    bundle_path = str(args.bundle_json)
    bundle = read_json(bundle_path)
    by_id = bundle.get("by_id") if isinstance(bundle, dict) else None
    if not isinstance(by_id, dict):
        raise SystemExit(f"bundle-json 结构不符合预期：{bundle_path}")

    tool_label = _extract_tool_label_from_bundle(by_id)

    wiki_refs, qa_refs, stats = _collect_bundle_refs_from_llm_rerank(
        bundle=bundle,
        llm_min_score=int(args.llm_rerank_min_score),
        mixcall_max_items_total=int(args.mixcall_max_items_total),
        mixcall_max_chars_each=int(args.mixcall_max_chars_each),
        qa_max_problems_total=int(args.qa_max_problems_total),
        qa_max_problem_chars=int(args.qa_max_problem_chars),
        qa_max_solution_chars=int(args.qa_max_solution_chars),
    )

    # 同时把"问题集（thumbnail+problem）"作为输入，让模型提炼宏观背景并介绍相关知识
    problem_set: List[Dict[str, Any]] = []
    for pid_str, entry in by_id.items():
        if not isinstance(entry, dict):
            continue
        p = entry.get("problem")
        if not isinstance(p, dict):
            continue
        problem_set.append(
            {
                "problem_id": str(p.get("id", pid_str)),
                "thumbnail": _truncate(str(p.get("thumbnail", "")).strip(), 800),
                "problem": _truncate(str(p.get("problem", "")).strip(), 3500),
            }
        )

    nb_spec = generate_step1_notebook_bundle_with_llm(
        tool_label=tool_label,
        problem_set=problem_set,
        wiki_refs=wiki_refs,
        qa_refs=qa_refs,
        model=model,
        api_base=api_base,
        api_key=api_key,
        temperature=float(args.temperature),
    )

    title = str(nb_spec.get("title", "")).strip() or "背景介绍"
    cells = nb_spec.get("cells")
    if not isinstance(cells, list) or not cells:
        raise SystemExit("模型输出的 notebook cells 为空或不是 list，请检查模型输出。")

    # 追加参考链接模块（不调用大模型，直接从 reranked JSON 提取）
    cells = _append_reference_links_module(cells, bundle)

    nb = _make_notebook(cells=cells, title=title)

    tkey = (tool_label.get("tool_unique_keys") or ["tool"])[0]
    out_ipynb = args.out_ipynb or f"/Users/dp/project/Tutorial_step1_bundle_{tkey}.ipynb"
    write_ipynb(out_ipynb, nb)
    print(f"已生成：{out_ipynb}")
    print(f"引用百科片段：{stats.get('wiki_refs')} 条（llm_relevance_score>={args.llm_rerank_min_score}）")
    print(f"引用 QA 问题：{stats.get('qa_refs')} 条（llm_relevance_score>={args.llm_rerank_min_score}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
