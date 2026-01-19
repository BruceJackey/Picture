#!/usr/bin/env python3
"""
Tutorial - Step 2（生成 Jupyter 教程 Notebook）

本脚本支持两种模式：

1) 单题模式（兼容旧逻辑）：给定 problem id，生成该题的解题代码（.py/.md）
2) 题集（同一工具集）模式：给定一组同类问题，生成一个结构化的 Jupyter Notebook（.ipynb），用于教学“如何使用这个工具集（Python 库）解决这一类问题”。

题集模式的 Notebook 行文逻辑：
（1）头部：对工具集（Python 库）做摘要介绍，告诉读者我们在介绍哪类工具/用途
（2）导入：根据给定问题集，确定需要 import 的工具，并对这些 import 进行概要介绍
（3）工具函数：分别为每个 import 的工具在单独模块中定义封装函数，并详细介绍（函数功能/输入输出/注意事项）
（4）多样例：主流程按“问题集”逐题/多样例调用上述函数，并解释每个函数输入输出（必要时用 matplotlib 等画图辅助理解）

输出：
  - 单题模式：
      - Tutorial_step2_{id}.py      （纯代码）
      - Tutorial_step2_{id}.md      （含代码块，便于阅读）
  - 题集模式：
      - Tutorial_step2_bundle_{tool_unique_key}.ipynb
      - Notebook 末尾会追加一个“反馈问卷”模块，用于收集建议，方便后续优化维护

环境变量（建议写入 .env）：
  - LITERATURE_API_BASE_URL
  - LITERATURE_API_AUTH_TOKEN
  - LITELLM_PROXY_API_BASE
  - LITELLM_PROXY_API_KEY
可选：
  - LITELLM_TUTORIAL_MODEL       默认: gemini-3-pro-preview
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
from urllib.parse import urlparse

from dotenv import load_dotenv


DEFAULT_PROBLEMS_FILE = "/Users/dp/project/problems_2275-2278.json"
DEFAULT_RETRIEVAL_BUNDLE_JSON = "/Users/dp/project/mixcall_qa_by_problem_ids.json"
SURVEY_URL = "https://dptechnology.feishu.cn/base/add/VwutaVitmdr6uWrYTW5cQ7LKnod"

# Tutorial Notebook 的通用模板（给大模型的硬约束参考）
NOTEBOOK_TEMPLATE_V1 = {
    "required_h2_headings": [
        "## 导入工具集",
        "## 工具介绍",
        "## 综合应用",
    ],
    "writing_preferences": [
        "目标优先：尽可能用工具库的内置/高层 API 解决问题，避免为了讲原理而手动实现底层积分/密度矩阵等推导计算。",
        "只有当确实没有合适的内置接口，或题目明确要求手动实现时，才允许写底层手算实现，并且需要解释为什么必须这样做。",
        "教程面向能直接复用代码解决问题的读者：强调可运行、可复用、可扩展、可排错。",
    ],
}


def read_json(path: str) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def read_ipynb_markdown_text(path: str, max_chars: int) -> str:
    """
    从 .ipynb 中提取 markdown 文本，作为后续步骤的参考（会截断）。
    """
    try:
        nb = read_json(path)
    except Exception:
        return ""
    cells = nb.get("cells") if isinstance(nb, dict) else None
    if not isinstance(cells, list):
        return ""
    parts: List[str] = []
    for c in cells:
        if not isinstance(c, dict):
            continue
        if c.get("cell_type") != "markdown":
            continue
        src = c.get("source", "")
        if isinstance(src, list):
            src = "".join(str(x) for x in src)
        if not isinstance(src, str):
            continue
        s = src.strip()
        if s:
            parts.append(s)
    return _truncate("\n\n".join(parts), max_chars)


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


def tool_detail_api(tool_unique_key: str, base_url: str, auth_token: str) -> Dict[str, Any]:
    parsed = urlparse(base_url)
    host = parsed.netloc
    path = f"{parsed.path}/api/v1/tool/detail?tool_unique_key={tool_unique_key}"
    headers = {"Content-Type": "application/json", "Authorization": auth_token}

    conn = http.client.HTTPSConnection(host)
    conn.request("GET", path, headers=headers)
    res = conn.getresponse()
    data = res.read()
    conn.close()

    text = data.decode("utf-8", errors="replace")
    return json.loads(text)


def _truncate(s: str, max_chars: int) -> str:
    s = (s or "").strip()
    if max_chars <= 0 or len(s) <= max_chars:
        return s
    return s[: max_chars - 3] + "..."

def _parse_mixcall_contents(
    mixcall_resp: Dict[str, Any],
    min_score: float,
    max_items: int,
    max_chars_each: int,
) -> List[Dict[str, Any]]:
    """
    解析 mixcall response，抽取 score>=min_score 的 content（兼容 items[*].contents[*] 结构）。
    返回：[{score, content, article_name?, article_id?}, ...]
    """
    data = mixcall_resp.get("data") if isinstance(mixcall_resp, dict) else None
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return []

    out: List[Dict[str, Any]] = []

    def _append(score_f: float, content: str, meta: Dict[str, Any]) -> None:
        nonlocal out
        content = (content or "").strip()
        if not content:
            return
        out.append(
            {
                "score": score_f,
                "content": _truncate(content, max_chars_each),
                **meta,
            }
        )

    for it in items:
        if not isinstance(it, dict):
            continue
        contents = it.get("contents")
        if isinstance(contents, list) and contents:
            article_name = it.get("article_name", "") or it.get("title", "")
            article_id = it.get("article_id", "")
            for c in contents:
                if not isinstance(c, dict):
                    continue
                score = c.get("score", c.get("scre", None))
                try:
                    score_f = float(score)
                except Exception:
                    continue
                if score_f < min_score:
                    continue
                content = c.get("content")
                if not isinstance(content, str) or not content.strip():
                    continue
                _append(score_f, content, {"article_name": str(article_name), "article_id": article_id})
                if max_items > 0 and len(out) >= max_items:
                    return out
            continue

        # fallback: item 自身带 score/content
        score = it.get("score", it.get("scre", None))
        try:
            score_f = float(score)
        except Exception:
            continue
        if score_f < min_score:
            continue
        content = it.get("content") or it.get("main_content")
        if not isinstance(content, str) or not content.strip():
            continue
        _append(score_f, content, {"title": it.get("title", "")})
        if max_items > 0 and len(out) >= max_items:
            return out

    return out

def _select_top_qa_snippets(
    qa_problems: List[Dict[str, Any]],
    max_items: int,
    max_problem_chars: int,
    max_solution_chars: int,
) -> List[Dict[str, Any]]:
    """
    选择 qa_retrieval.problems 里 Top-N（按 retrieval_score 降序），并截断字段。
    """
    if not isinstance(qa_problems, list):
        return []
    scored: List[Tuple[float, Dict[str, Any]]] = []
    for p in qa_problems:
        if not isinstance(p, dict):
            continue
        try:
            s = float(p.get("retrieval_score", 0.0))
        except Exception:
            s = 0.0
        scored.append((s, p))
    scored.sort(key=lambda x: x[0], reverse=True)

    out: List[Dict[str, Any]] = []
    for s, p in scored[: max(0, int(max_items))]:
        sols = p.get("solutions")
        sols_out: Any
        if isinstance(sols, dict):
            sols_out = {
                "answer": _truncate(str(sols.get("answer", "")), max_solution_chars),
                "solution": _truncate(str(sols.get("solution", "")), max_solution_chars),
            }
        else:
            sols_out = _truncate(str(sols or ""), max_solution_chars)

        out.append(
            {
                "problem_id": str(p.get("problem_id", "")),
                "topic_name": p.get("topic_name", ""),
                "difficulty": p.get("difficulty", ""),
                "education_level": p.get("education_level", ""),
                "retrieval_score": s,
                "thumbnail": _truncate(str(p.get("thumbnail", "")), 800),
                "problem": _truncate(str(p.get("problem", "")), max_problem_chars),
                "solutions": sols_out,
            }
        )
    return out

def _build_per_problem_background_from_bundle(
    bundle: Dict[str, Any],
    problem_id: int,
    *,
    mixcall_min_score: float,
    mixcall_max_items: int,
    mixcall_max_chars_each: int,
    qa_max_items: int,
    qa_max_problem_chars: int,
    qa_max_solution_chars: int,
) -> Dict[str, Any]:
    """
    从 mixcall_qa_by_problem_ids.json 的 by_id 里，按 problem_id 抽取少量背景材料。
    """
    by_id = bundle.get("by_id") if isinstance(bundle, dict) else None
    if not isinstance(by_id, dict):
        return {}
    entry = by_id.get(str(problem_id))
    if not isinstance(entry, dict):
        return {}

    mixcall_resp = None
    mixcall = entry.get("mixcall")
    if isinstance(mixcall, dict):
        mixcall_resp = mixcall.get("response")
    mix_refs: List[Dict[str, Any]] = []
    if isinstance(mixcall_resp, dict):
        mix_refs = _parse_mixcall_contents(
            mixcall_resp=mixcall_resp,
            min_score=mixcall_min_score,
            max_items=int(mixcall_max_items),
            max_chars_each=int(mixcall_max_chars_each),
        )

    qa_refs: List[Dict[str, Any]] = []
    qa = entry.get("qa_retrieval")
    qa_problems = qa.get("problems") if isinstance(qa, dict) else None
    if isinstance(qa_problems, list):
        qa_refs = _select_top_qa_snippets(
            qa_problems,
            max_items=int(qa_max_items),
            max_problem_chars=int(qa_max_problem_chars),
            max_solution_chars=int(qa_max_solution_chars),
        )

    return {
        "problem_id": problem_id,
        "mixcall_refs": mix_refs,
        "qa_refs": qa_refs,
    }


def build_tool_tutorial_refs(tool_detail: Dict[str, Any], max_entries: int, max_chars_each: int) -> List[Dict[str, Any]]:
    data = tool_detail.get("data") if isinstance(tool_detail, dict) else None
    tutorial = data.get("tutorial") if isinstance(data, dict) else None
    if not isinstance(tutorial, list):
        return []

    out: List[Dict[str, Any]] = []
    for t in tutorial[:max_entries]:
        if not isinstance(t, dict):
            continue
        out.append(
            {
                "practice_id": t.get("practice_id"),
                "language": t.get("language"),
                "introduction": _truncate(str(t.get("introduction", "")), max_chars_each),
                "problem": _truncate(str(t.get("problem", "")), max_chars_each),
                "solution": _truncate(str(t.get("solution", "")), max_chars_each),
                "answer": _truncate(str(t.get("answer", "")), max_chars_each),
            }
        )
    return out


def _tool_summary_from_detail(tool_detail: Dict[str, Any]) -> Dict[str, Any]:
    """
    把 tool_detail 的关键信息抽成一个较短的 summary，避免 prompt token 爆炸。
    """
    td = tool_detail.get("data", {}) if isinstance(tool_detail, dict) else {}
    if not isinstance(td, dict):
        td = {}
    return {
        "name": td.get("name"),
        "version": td.get("version"),
        "avatar_url": td.get("avatar_url"),
        "profile": td.get("profile"),
        "key_points": td.get("key_points"),
        "overview": _truncate(str(td.get("overview", "")), 6000),
        "primary_language": td.get("primary_language"),
        "license": td.get("license"),
        "repo_url": td.get("repo_url"),
        "help_urls": td.get("help_urls"),
        "docker_image_uri": td.get("docker_image_uri"),
        "usage_entry_command": td.get("usage_entry_command"),
        "page_summary": td.get("page_summary"),
        "sub_domains": td.get("sub_domains"),
    }


def _collect_problem_set_from_problems_file(
    *,
    problems: Any,
    tool_unique_key: str,
    include_problem_ids: Optional[Sequence[int]],
    max_problems: int,
) -> Tuple[str, str, List[Dict[str, Any]]]:
    """
    从 problems_*.json（列表）中抽取“同一工具集的一组题”：
    每题包含 thumbnail/problem/tool_unique_key/tool_name/id。
    """
    if not isinstance(problems, list):
        raise ValueError("problems-file 不是 list，无法生成题集 notebook")

    ids_filter: Optional[set[int]] = None
    if include_problem_ids:
        ids_filter = set(int(x) for x in include_problem_ids)

    out: List[Dict[str, Any]] = []
    inferred_tool_name = ""

    for p in problems:
        if max_problems > 0 and len(out) >= max_problems:
            break
        if not isinstance(p, dict):
            continue

        tkey = str(p.get("tool_unique_key", "")).strip()
        if tkey != tool_unique_key:
            continue

        try:
            pid = int(p.get("id"))
        except Exception:
            continue
        if ids_filter is not None and pid not in ids_filter:
            continue

        tname = str(p.get("tool_name", "")).strip()
        if tname and not inferred_tool_name:
            inferred_tool_name = tname

        thumb = str(p.get("thumbnail", "")).strip()
        prob = str(p.get("problem", "")).strip()
        if not thumb or not prob:
            continue

        out.append(
            {
                "problem_id": pid,
                "thumbnail": thumb,
                "problem": prob,
                "tool_unique_key": tkey,
                "tool_name": tname,
            }
        )

    out.sort(key=lambda x: int(x.get("problem_id", 0)))
    if not out:
        raise ValueError("题集为空：请检查 --problems-file / --tool-unique-key / --problem-ids 过滤条件")

    return tool_unique_key, inferred_tool_name, out


def _append_survey_module(cells: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    在 Notebook 末尾追加一个反馈问卷模块（强制存在，便于后续迭代维护）。
    """
    cells = list(cells or [])
    cells.append(
        {
            "cell_type": "markdown",
            "source": (
                "## 反馈问卷（帮助我们持续改进教程）\n\n"
                "欢迎你在完成本 Tutorial 后填写问卷，告诉我们哪些地方好用/不好用、还希望增加哪些内容：\n\n"
                f"- 问卷链接：[{SURVEY_URL}]({SURVEY_URL})\n"
            ),
        }
    )
    return cells


def write_ipynb(path: str, nb: Dict[str, Any]) -> None:
    """
    以 nbformat v4 的 JSON 结构写入 .ipynb。
    """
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

    # 基础 metadata（不强依赖具体 kernel；用户可在本地打开后自行选择 kernel）
    return {
        "cells": nb_cells,
        "metadata": {
            "title": title,
            "language_info": {"name": "python"},
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }

def _cells_to_compact_text(cells: List[Dict[str, Any]], max_chars: int) -> str:
    """
    将 cells 压缩成可喂给模型的文本参考（用于第二步引用第一步产物）。
    """
    parts: List[str] = []
    for c in cells or []:
        if not isinstance(c, dict):
            continue
        ctype = c.get("cell_type")
        src = c.get("source", "")
        if isinstance(src, list):
            src = "".join(str(x) for x in src)
        if not isinstance(src, str) or not src.strip():
            continue
        if ctype == "code":
            parts.append("```python\n" + src.strip() + "\n```")
        else:
            parts.append(src.strip())
    return _truncate("\n\n".join(parts), max_chars)




def generate_tutorial_part1_cells_with_llm(
    *,
    model: str,
    api_base: str,
    api_key: str,
    temperature: float,
    tool_unique_key: str,
    tool_name: str,
    tool_detail: Dict[str, Any],
    tool_tutorial_refs: List[Dict[str, Any]],
    problems: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    第一部分：只生成「导入工具集 + 工具介绍」（不生成综合应用）。
    输出 JSON：{title, cells}
    """
    from openai import OpenAI  # type: ignore

    client = OpenAI(api_key=api_key, base_url=api_base)
    tool_summary = _tool_summary_from_detail(tool_detail)

    system = (
        "你是一个科研工具教程（Tutorial）作者。"
        "你现在只需要生成 Notebook 的第一部分：导入工具集 + 工具介绍。"
        "\n\n"
        "输入包含：\n"
        "- 问题集（用于推断需要哪些模块/组件）\n"
        "- 工具详情（profile/overview/help_urls/docker/usage 等）\n"
        "- 工具 tutorial 参考（可能含示例代码与典型 import）\n\n"
        "硬性要求：\n"
        "- 只输出严格 JSON，不要 markdown，不要解释文字。\n"
        "- JSON 必须包含 title 和 cells。\n"
        '- cells 元素结构：{"cell_type":"markdown"|"code","source":"..."}\n'
        "- 教程文本必须为简体中文；code cell 的注释/docstring 也必须为简体中文。\n"
        "- Notebook 第一格必须是 markdown，且以一级标题开头：# {工具名} 教程\n"
        "- **紧接标题下方必须写 3-4 句话的工具集概括**（必须基于 tool_summary 的 profile/overview/key_points 等信息，不要编造；不要写列表）。\n"
        "- 该部分必须且只能包含以下两个二级标题（标题文本必须完全一致）：\n"
        "  - ## 导入工具集\n"
        "  - ## 工具介绍\n"
        "- 「导入工具集」：首先要给出该工具集的概要介绍，该工具集是什么，用于解决什么问题，然后给出 import，并对每个 import 的模块/对象做概要介绍（用途、关键输入输出、参数含义与类型，必要时举例）。\n"
        "- 「工具介绍」：以“讲解 + 封装函数”为主。先讲解后封装，每个核心工具对应一个封装函数（输入/输出清晰、可复用），并详细说明参数含义/类型/可选值,封装函数要尽量使用工具集的API，不要重新实现。\n"
        "- 不要输出整段 tool_detail 原文，只引用必要信息。\n"
    )

    user_payload = {
        "task": "tutorial_step2_part1_imports_and_tools",
        "tool_unique_key": tool_unique_key,
        "tool_name": tool_name,
        "tool_summary": tool_summary,
        "tool_tutorial_references": tool_tutorial_refs,
        "problem_set": problems,
        "output_contract": {"format": "json", "fields": {"title": "string", "cells": [{"cell_type": "markdown|code", "source": "string"}]}},
    }

    resp = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
        ],
        temperature=temperature,
    )
    return extract_json_object(resp.choices[0].message.content or "")


def ensure_title_cell_has_tool_overview(
    *,
    cells: List[Dict[str, Any]],
    tool_name: str,
    tool_summary: Dict[str, Any],
    model: str,
    api_base: str,
    api_key: str,
    temperature: float,
) -> List[Dict[str, Any]]:
    """
    兜底修复：若 Part1 生成的第一格只有标题，没有紧随其后的 3-4 句工具概括，则补齐。
    """
    from openai import OpenAI  # type: ignore

    if not isinstance(cells, list) or not cells:
        return cells
    first = cells[0] if isinstance(cells[0], dict) else None
    if not isinstance(first, dict) or first.get("cell_type") != "markdown":
        return cells
    src = first.get("source", "")
    if isinstance(src, list):
        src = "".join(str(x) for x in src)
    if not isinstance(src, str):
        return cells

    s = src.strip()
    # 如果第一格除了标题之外已有内容，则认为满足
    lines = [x.rstrip() for x in s.splitlines() if x.strip()]
    if len(lines) >= 2:
        return cells
    if not lines or not lines[0].lstrip().startswith("#"):
        return cells

    client = OpenAI(api_key=api_key, base_url=api_base)
    system = (
        "你是科研工具简介撰写助手。"
        "请基于给定的 tool_summary，写一段 3-4 句话的中文概括，放在教程标题下方。"
        "要求：简洁、准确、不要列表、不要编造，不要引用外部链接。"
        "只输出纯文本段落，不要 JSON，不要 markdown code block。"
    )
    user = {
        "tool_name": tool_name,
        "tool_summary": tool_summary,
        "sentences": "3-4",
    }
    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": json.dumps(user, ensure_ascii=False)}],
        temperature=float(temperature),
    )
    para = (resp.choices[0].message.content or "").strip()
    if not para:
        return cells

    first["source"] = lines[0] + "\n\n" + para.strip() + "\n"
    cells[0] = first
    return cells


def generate_tutorial_part2_cells_with_llm(
    *,
    model: str,
    api_base: str,
    api_key: str,
    temperature: float,
    tool_unique_key: str,
    tool_name: str,
    problems: List[Dict[str, Any]],
    part1_reference_text: str,
    step1_background: str,
    per_problem_background: Dict[str, Any],
) -> Dict[str, Any]:
    """
    第二部分：只生成「综合应用」（不再生成导入/工具介绍）。
    输出 JSON：{cells}
    """
    from openai import OpenAI  # type: ignore

    client = OpenAI(api_key=api_key, base_url=api_base)

    system = (
        "你是一个科研工具教程（Tutorial）作者。"
        "你现在只需要生成 Notebook 的第二部分：综合应用。"
        "\n\n"
        "你会获得：\n"
        "- 问题集（每个案例必须对应其中一个 problem）\n"
        "- 第一部分（导入工具集+工具介绍）的参考文本（包含 import 与封装函数实现）\n"
        "- Step1 背景介绍（供你写每个案例的宏观背景说明）\n"
        "- 每个 problem 的检索背景材料（mixcall + QA，供你写每个案例的简短理论背景说明）\n\n"
        "硬性要求：\n"
        "- 只输出严格 JSON，不要 markdown，不要解释文字。\n"
        "- JSON 必须包含 cells（允许包含 title，但会被忽略）。\n"
        '- cells 元素结构：{"cell_type":"markdown"|"code","source":"..."}\n'
        "- 教程文本必须为简体中文；code cell 的注释/docstring 也必须为简体中文。\n"
        "- 该部分必须以 markdown 二级标题开始：## 综合应用\n"
        "- **禁止**出现「## 导入工具集」「## 工具介绍」。\n"
        "- 案例要求：\n"
        "  - 每个案例对应一个 problem（按 problem_set 的顺序逐个覆盖，不要合并、不遗漏）。\n"
        "  - 每个案例先写一个小节：\"理论背景说明\"（3-6 句话即可，不要复杂推导）。\n"
        "    背景说明需要结合：Step1 背景 + 当前 problem 的 mixcall/QA 摘要，点到为止。\n"
        "  - 随后再写：目标、输入、输出、代码实现与结果解释。\n"
        "- 代码必须复用第一部分已定义的封装函数（不要重新定义同名函数）。\n"
    )

    user_payload = {
        "task": "tutorial_step2_part2_applications",
        "tool_unique_key": tool_unique_key,
        "tool_name": tool_name,
        "problem_set": problems,
        "part1_reference": part1_reference_text,
        "step1_background_reference": step1_background,
        "per_problem_background_reference": per_problem_background,
        "output_contract": {"format": "json", "fields": {"cells": [{"cell_type": "markdown|code", "source": "string"}]}},
    }

    resp = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
        ],
        temperature=temperature,
    )
    return extract_json_object(resp.choices[0].message.content or "")


def main() -> int:
    load_dotenv()

    parser = argparse.ArgumentParser(description="Tutorial Step2: 从题集生成 Jupyter 教程 Notebook")
    parser.add_argument("--tool-unique-key", required=True, help="同一工具集的 tool_unique_key（例如 pyscf_pyscf）")
    parser.add_argument("--problems-file", default=DEFAULT_PROBLEMS_FILE, help="题目来源 JSON")
    parser.add_argument("--max-tool-tutorial", type=int, default=8, help="工具 tutorial 参考条数")
    parser.add_argument("--max-tool-tutorial-chars", type=int, default=2500, help="每条 tutorial 参考最大字符数")
    parser.add_argument("--temperature", type=float, default=0.2, help="大模型写作温度")

    # 题集模式参数/输出
    parser.add_argument(
        "--problem-ids",
        nargs="*",
        type=int,
        default=None,
        help="题集模式：仅选择这些 problem id（可不填，默认使用 problems-file 中符合 tool_unique_key 的全部）",
    )
    parser.add_argument("--max-problems", type=int, default=10, help="题集模式：最多取多少题进入 notebook")
    parser.add_argument("--out-ipynb", default=None, help="题集模式：输出 .ipynb 路径（默认 Tutorial_step2_{tool}.ipynb）")
    parser.add_argument(
        "--retrieval-bundle-json",
        default=DEFAULT_RETRIEVAL_BUNDLE_JSON,
        help="题集模式：用于案例理论背景的检索汇总 JSON（默认 mixcall_qa_by_problem_ids.json）",
    )
    parser.add_argument(
        "--step1-ipynb",
        default=None,
        help="题集模式：前置 Step1 生成的 ipynb（作为 Step2 写作参考的一部分，可选）",
    )
    parser.add_argument("--step1-max-chars", type=int, default=12000, help="题集模式：读取 Step1 ipynb 作为参考时的最大字符数")
    parser.add_argument("--mixcall-min-score", type=float, default=0.6, help="题集模式：案例背景引用的 mixcall 最低 score（默认 0.6）")
    parser.add_argument("--mixcall-max-items", type=int, default=3, help="题集模式：每个案例最多引用多少条 mixcall 片段（默认 3）")
    parser.add_argument("--mixcall-max-chars-each", type=int, default=900, help="题集模式：每条 mixcall 片段最大字符数")
    parser.add_argument("--qa-max-items", type=int, default=3, help="题集模式：每个案例最多引用多少条 QA（默认 3）")
    parser.add_argument("--qa-max-problem-chars", type=int, default=900, help="题集模式：每条 QA 的 problem 最大字符数")
    parser.add_argument("--qa-max-solution-chars", type=int, default=800, help="题集模式：每条 QA 的 solutions 最大字符数")
    parser.add_argument("--part1-max-chars", type=int, default=16000, help="题集模式：将 Part1 cells 压缩为参考文本的最大字符数")
    args = parser.parse_args()

    # LLM config
    api_base = os.getenv("LITELLM_PROXY_API_BASE", "").strip()
    api_key = os.getenv("LITELLM_PROXY_API_KEY", "").strip()
    model = os.getenv("LITELLM_TUTORIAL_MODEL", "gemini-3-pro-preview").strip()
    if not api_base or not api_key:
        raise SystemExit("缺少环境变量 LITELLM_PROXY_API_BASE / LITELLM_PROXY_API_KEY（用于调用大模型）")

    # tool detail api config
    base_url = os.getenv("LITERATURE_API_BASE_URL", "").strip()
    auth_token = os.getenv("LITERATURE_API_AUTH_TOKEN", "").strip()
    if not base_url or not auth_token:
        raise SystemExit("缺少环境变量 LITERATURE_API_BASE_URL / LITERATURE_API_AUTH_TOKEN（用于 tool_detail_api）")

    tool_key = str(args.tool_unique_key).strip()
    problems_all = read_json(args.problems_file)
    tool_key, tool_name, problem_set = _collect_problem_set_from_problems_file(
        problems=problems_all,
        tool_unique_key=tool_key,
        include_problem_ids=args.problem_ids,
        max_problems=int(args.max_problems),
    )

    # Step1 生成内容作为参考（可选）
    step1_background = ""
    if args.step1_ipynb:
        step1_background = read_ipynb_markdown_text(str(args.step1_ipynb), max_chars=int(args.step1_max_chars))

    # 每个 problem 的检索背景材料（mixcall + QA）
    retrieval_bundle = read_json(str(args.retrieval_bundle_json))
    per_problem_background: Dict[str, Any] = {}
    for pr in problem_set:
        try:
            pid = int(pr.get("problem_id"))
        except Exception:
            continue
        per_problem_background[str(pid)] = _build_per_problem_background_from_bundle(
            retrieval_bundle,
            pid,
            mixcall_min_score=float(args.mixcall_min_score),
            mixcall_max_items=int(args.mixcall_max_items),
            mixcall_max_chars_each=int(args.mixcall_max_chars_each),
            qa_max_items=int(args.qa_max_items),
            qa_max_problem_chars=int(args.qa_max_problem_chars),
            qa_max_solution_chars=int(args.qa_max_solution_chars),
        )

    tool_detail = tool_detail_api(tool_key, base_url=base_url, auth_token=auth_token)
    tool_tutorial_refs = build_tool_tutorial_refs(
        tool_detail, max_entries=int(args.max_tool_tutorial), max_chars_each=int(args.max_tool_tutorial_chars)
    )

    # Part 1：导入工具集 + 工具介绍（单独一次生成）
    part1 = generate_tutorial_part1_cells_with_llm(
        model=model,
        api_base=api_base,
        api_key=api_key,
        temperature=float(args.temperature),
        tool_unique_key=tool_key,
        tool_name=tool_name,
        tool_detail=tool_detail,
        tool_tutorial_refs=tool_tutorial_refs,
        problems=problem_set,
    )
    title = str(part1.get("title", "")).strip() or f"工具教程：{tool_name or tool_key}"
    part1_cells = part1.get("cells")
    if not isinstance(part1_cells, list) or not part1_cells:
        raise SystemExit("Part1 输出的 notebook cells 为空或不是 list，请检查模型输出。")

    part1_ref_text = _cells_to_compact_text(part1_cells, max_chars=int(args.part1_max_chars))

    # Part 2：综合应用（单独一次生成）
    part2 = generate_tutorial_part2_cells_with_llm(
        model=model,
        api_base=api_base,
        api_key=api_key,
        temperature=float(args.temperature),
        tool_unique_key=tool_key,
        tool_name=tool_name,
        problems=problem_set,
        part1_reference_text=part1_ref_text,
        step1_background=step1_background,
        per_problem_background=per_problem_background,
    )
    part2_cells = part2.get("cells")
    if not isinstance(part2_cells, list) or not part2_cells:
        raise SystemExit("Part2 输出的 notebook cells 为空或不是 list，请检查模型输出。")

    # 合并两部分
    cells = list(part1_cells) + list(part2_cells)
    cells = _append_survey_module(cells)
    nb = _make_notebook(cells=cells, title=title)
    out_ipynb = args.out_ipynb or f"/Users/dp/project/Tutorial_step2_bundle_{tool_key}.ipynb"
    write_ipynb(out_ipynb, nb)
    print(f"已生成：{out_ipynb}")
    print(f"题目数：{len(problem_set)}")
    print(f"工具 tutorial 参考：{len(tool_tutorial_refs)} 条")
    print(f"模型：{model}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

