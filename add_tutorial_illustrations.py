#!/usr/bin/env python3
"""
为 Tutorial Notebook 自动生成“插图 prompts + 插图文件”。

支持两种输入：
1) Markdown：分析整篇 Markdown 并决定插图位置，然后生成图片并插入 Markdown
2) Jupyter Notebook（推荐）：从 ipynb 中抽取结构化片段，生成参考图，并可选把图片插回 ipynb

流程：
1) 读取已有 Markdown（例如 Tutorial_step1_2275.md）
2) 调用大模型分析哪些地方更适合用图示，并输出多个插图 prompt（严格 JSON）
3) 调用图像模型（参考 first.py 的用法）逐个生成图片（png）
4) 在 Markdown 里插入图片引用，生成 *_with_figures.md

依赖环境变量（建议写入 .env）：
  - LITELLM_PROXY_API_BASE
  - LITELLM_PROXY_API_KEY
可选：
  - LITELLM_TEXT_MODEL   默认 gemini-2.5-pro
  - LITELLM_IMAGE_MODEL  默认 gemini-3-pro-image-preview
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from dotenv import load_dotenv


def read_text(path: str) -> str:
    return Path(path).read_text(encoding="utf-8")

def read_json(path: str) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_text(path: str, text: str) -> None:
    Path(path).write_text(text, encoding="utf-8")


def write_json(path: str, obj: Any) -> None:
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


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
        # 常见失败原因：LaTeX 反斜杠（如 \mu）或字符串内真实换行导致 Invalid \escape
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

                if escape:
                    if ch in ['"', "\\", "/", "b", "f", "n", "r", "t"]:
                        out_chars.append(ch)
                        escape = False
                        i += 1
                        continue
                    if ch == "u":
                        if i + 4 < len(s) and re.match(r"[0-9a-fA-F]{4}", s[i + 1 : i + 5] or ""):
                            out_chars.append("u")
                            out_chars.append(s[i + 1 : i + 5])
                            i += 5
                            escape = False
                            continue
                        out_chars.append("\\u")
                        escape = False
                        i += 1
                        continue

                    out_chars.append("\\\\")
                    out_chars.append(ch)
                    escape = False
                    i += 1
                    continue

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

            if escape:
                out_chars.append("\\\\")
            return "".join(out_chars)

        return json.loads(_sanitize_json_like(raw))


@dataclass
class FigurePlan:
    figure_id: int
    title: str
    caption: str
    insert_after_heading: str
    prompt: str
    negative_prompt: str = ""

@dataclass
class KnowledgePoint:
    cell_index: int
    title: str
    markdown: str


@dataclass
class IllustrationTarget:
    """
    ipynb 模式下的“插图目标”。
    - kind="concept": 核心概念（通常是 "#### ..."）
    - kind="case_background": 综合应用案例的理论背景（通常在 "## 综合应用" 下，"### n. ..." 案例里）
    """
    kind: str
    cell_index: int
    title: str
    anchor_heading: str
    markdown: str


def _cell_source_to_str(src: Any) -> str:
    if src is None:
        return ""
    if isinstance(src, str):
        return src
    if isinstance(src, list):
        # ipynb 可能用 list[str] 存 source
        return "".join(str(x) for x in src)
    return str(src)


def extract_knowledge_points_from_ipynb(nb: Dict[str, Any]) -> List[KnowledgePoint]:
    """
    约定：Step1 ipynb 中每个知识点是一个 markdown cell，且以
      "## 知识点：" 开头（或包含该行）。
    """
    cells = nb.get("cells")
    if not isinstance(cells, list):
        return []

    out: List[KnowledgePoint] = []
    for idx, c in enumerate(cells):
        if not isinstance(c, dict):
            continue
        if str(c.get("cell_type", "")).strip() != "markdown":
            continue
        md = _cell_source_to_str(c.get("source", "")).strip()
        if not md:
            continue

        m = re.search(r"^##\s*知识点：\s*(.+?)\s*$", md, flags=re.MULTILINE)
        if not m:
            continue
        title = m.group(1).strip()
        if not title:
            continue
        out.append(KnowledgePoint(cell_index=idx, title=title, markdown=md))
    return out


def _extract_targets_from_final_notebook_ipynb(nb: Dict[str, Any]) -> List[IllustrationTarget]:
    """
    面向“最终合并版”教程 Notebook 的抽取逻辑：
    - 核心概念：在 "### 核心概念" 之后出现的 "#### xxx" 片段（通常每个概念一个 markdown cell）
    - 案例理论背景：在 "## 综合应用" 之后出现的 "### n. xxx" 案例中，
      抽取 **理论背景说明** 到 **目标** 之间的段落，用于生成插图。
    """
    cells = nb.get("cells")
    if not isinstance(cells, list):
        return []

    targets: List[IllustrationTarget] = []
    in_core_concepts = False
    in_applications = False

    for idx, c in enumerate(cells):
        if not isinstance(c, dict):
            continue
        if str(c.get("cell_type", "")).strip() != "markdown":
            continue
        md = _cell_source_to_str(c.get("source", "")).strip()
        if not md:
            continue

        # 状态开关
        if re.search(r"^###\s*核心概念\s*$", md, flags=re.MULTILINE):
            in_core_concepts = True
            in_applications = False
        if re.search(r"^##\s*综合应用\s*$", md, flags=re.MULTILINE):
            in_applications = True
            in_core_concepts = False

        # 1) 核心概念（####）
        if in_core_concepts:
            m = re.search(r"^####\s+(.+?)\s*$", md, flags=re.MULTILINE)
            if m:
                title = m.group(1).strip()
                heading = f"#### {title}"
                targets.append(
                    IllustrationTarget(
                        kind="concept",
                        cell_index=idx,
                        title=title,
                        anchor_heading=heading,
                        markdown=md,
                    )
                )
                continue

        # 2) 案例理论背景（### n. ... + 理论背景说明段落）
        if in_applications:
            m_case = re.search(r"^###\s*\d+\.\s*(.+?)\s*$", md, flags=re.MULTILINE)
            if not m_case:
                continue
            case_title = m_case.group(0).strip()  # 保留完整 "### n. xxx" 作为唯一锚点
            # 提取理论背景段落：理论背景说明 -> 目标（或 代码实现）
            lines = md.splitlines()
            try:
                bg_start = next(i for i, line in enumerate(lines) if line.strip() in {"**理论背景说明**", "理论背景说明"})
            except StopIteration:
                continue
            # end before **目标** or **代码实现**
            bg_end = None
            for i in range(bg_start + 1, len(lines)):
                if lines[i].strip().startswith("**目标**") or lines[i].strip().startswith("**代码实现**"):
                    bg_end = i
                    break
            if bg_end is None:
                bg_end = len(lines)
            # 给模型的片段：保留案例标题 + 理论背景段落（避免把“代码实现/目标”等混进去）
            bg_md = "\n".join([case_title, ""] + lines[bg_start:bg_end]).strip()
            # 标题用于图名更短一些
            short_title = m_case.group(1).strip()
            targets.append(
                IllustrationTarget(
                    kind="case_background",
                    cell_index=idx,
                    title=short_title,
                    anchor_heading=case_title,
                    markdown=bg_md,
                )
            )

    return targets


def suggest_figures_for_knowledge_points_with_llm(
    points: List[KnowledgePoint],
    max_figures_per_point: int,
    temperature: float,
    label_lang: str,
    note: str,
) -> List[FigurePlan]:
    """
    对每个知识点生成 1~N 张参考图（默认每点 1 张更稳）。
    insert_after_heading：用知识点标题行（例如 "## 知识点：基组 (Basis Set)"）作为插入锚点。
    """
    from openai import OpenAI  # type: ignore

    api_base = os.getenv("LITELLM_PROXY_API_BASE", "").strip()
    api_key = os.getenv("LITELLM_PROXY_API_KEY", "").strip()
    text_model = os.getenv("LITELLM_TEXT_MODEL", "gemini-2.5-pro").strip()
    if not api_base or not api_key:
        raise RuntimeError("缺少环境变量 LITELLM_PROXY_API_BASE / LITELLM_PROXY_API_KEY")

    client = OpenAI(api_key=api_key, base_url=api_base)

    lang_hint = (
        "图中所有文字标注使用简体中文。"
        if label_lang.lower() in {"zh", "zh-cn", "zh_cn", "zh-hans", "zh-hans-cn"}
        else f"All text labels in the figure must be in {label_lang}."
    )

    system = (
        "你是科学教程的可视化设计师。"
        "我会给你一个“知识点”的讲解内容（Markdown）。"
        "请你为该知识点设计 1 张“参考图”，用于帮助读者快速理解。\n\n"
        "输出要求：\n"
        "- 必须输出严格 JSON，不要 markdown code block。\n"
        "- JSON 结构：{ \"figures\": [ ... ] }\n"
        "- figures 每项字段：\n"
        "  - figure_id: 从 1 开始递增（在本次请求内递增即可）\n"
        "  - title: 图名（短）\n"
        "  - caption: 图注（1-3 句）\n"
        "  - insert_after_heading: 固定返回我给你的 heading 原文（用于后续插入），不要自己编造别的 heading\n"
        "  - prompt: 画图提示词（要求是清晰的科学示意图/流程图/几何图）\n"
        "  - negative_prompt: 需要避免的内容（可选）\n"
        f"- 每个知识点最多给 {max_figures_per_point} 张图。\n"
        "- 图示风格建议：白底、矢量风、清晰标注、少量颜色区分、含必要坐标轴/符号。\n"
        "- 不要画人物脸或照片风格，不要写长段文字进图里，尽量用少量标签。\n"
        f"- 语言要求：{lang_hint}\n"
    )

    if not note.strip():
        note = (
            "请优先考虑：关键概念的结构/几何示意图、变量/矢量/坐标系示意、矩阵/算符关系示意、"
            "步骤流程图、单位与换算示意。避免画照片风格。"
        )

    plans: List[FigurePlan] = []
    next_global_id = 1

    for kp in points:
        heading = f"## 知识点：{kp.title}"
        user = {
            "knowledge_point_title": kp.title,
            "insert_after_heading": heading,
            "markdown": kp.markdown,
            "max_figures": max_figures_per_point,
            "label_language": label_lang,
            "note": note,
        }
        resp = client.chat.completions.create(
            model=text_model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": json.dumps(user, ensure_ascii=False)},
            ],
            temperature=temperature,
        )
        data = extract_json_object(resp.choices[0].message.content or "")
        figs = data.get("figures")
        if not isinstance(figs, list):
            continue

        local: List[FigurePlan] = []
        for it in figs:
            if not isinstance(it, dict):
                continue
            title = str(it.get("title", "")).strip()
            caption = str(it.get("caption", "")).strip()
            insert_after_heading = str(it.get("insert_after_heading", "")).strip() or heading
            prompt = str(it.get("prompt", "")).strip()
            negative_prompt = str(it.get("negative_prompt", "")).strip()
            if not title or not caption or not prompt:
                continue
            local.append(
                FigurePlan(
                    figure_id=0,  # 稍后统一编号
                    title=title,
                    caption=caption,
                    insert_after_heading=insert_after_heading,
                    prompt=prompt,
                    negative_prompt=negative_prompt,
                )
            )
            if len(local) >= max_figures_per_point:
                break

        for p in local:
            p.figure_id = next_global_id
            next_global_id += 1
            plans.append(p)

    if not plans:
        raise ValueError("没有得到有效的知识点插图计划（figures 为空）")
    return plans


def suggest_figures_for_targets_with_llm(
    targets: List[IllustrationTarget],
    max_figures_per_target: int,
    temperature: float,
    label_lang: str,
    note: str,
) -> List[FigurePlan]:
    """
    对每个目标生成 1~N 张参考图（默认每目标 1 张更稳）。
    insert_after_heading：使用 target.anchor_heading 作为插入锚点（必须原样返回）。
    """
    from openai import OpenAI  # type: ignore

    api_base = os.getenv("LITELLM_PROXY_API_BASE", "").strip()
    api_key = os.getenv("LITELLM_PROXY_API_KEY", "").strip()
    text_model = os.getenv("LITELLM_TEXT_MODEL", "gemini-2.5-pro").strip()
    if not api_base or not api_key:
        raise RuntimeError("缺少环境变量 LITELLM_PROXY_API_BASE / LITELLM_PROXY_API_KEY")

    client = OpenAI(api_key=api_key, base_url=api_base)

    lang_hint = (
        "图中所有文字标注使用简体中文。"
        if label_lang.lower() in {"zh", "zh-cn", "zh_cn", "zh-hans", "zh-hans-cn"}
        else f"All text labels in the figure must be in {label_lang}."
    )

    system = (
        "你是科学教程的可视化设计师。"
        "我会给你一个教程片段（Markdown），你需要为它设计 1 张“参考图”，用于帮助读者快速理解。"
        "\n\n"
        "输出要求：\n"
        "- 必须输出严格 JSON，不要 markdown code block。\n"
        "- JSON 结构：{ \"figures\": [ ... ] }\n"
        "- figures 每项字段：\n"
        "  - figure_id: 从 1 开始递增（在本次请求内递增即可）\n"
        "  - title: 图名（短）\n"
        "  - caption: 图注（1-3 句）\n"
        "  - insert_after_heading: 固定返回我给你的 heading 原文（用于后续插入），不要自己编造别的 heading\n"
        "  - prompt: 画图提示词（要求是清晰的科学示意图/流程图/几何图）\n"
        "  - negative_prompt: 需要避免的内容（可选）\n"
        f"- 每个目标最多给 {max_figures_per_target} 张图。\n"
        "- 图示风格建议：白底、矢量风、清晰标注、少量颜色区分、含必要坐标轴/符号。\n"
        "- 不要画人物脸或照片风格，不要写长段文字进图里，尽量用少量标签。\n"
        f"- 语言要求：{lang_hint}\n"
    )

    if not note.strip():
        note = (
            "请优先考虑：关键概念的结构/几何示意图、变量/矢量/坐标系示意、矩阵/算符关系示意、"
            "步骤流程图、单位与换算示意。避免画照片风格。"
        )

    plans: List[FigurePlan] = []
    next_global_id = 1

    for t in targets:
        heading = t.anchor_heading
        user = {
            "target_kind": t.kind,
            "target_title": t.title,
            "insert_after_heading": heading,
            "markdown": t.markdown,
            "max_figures": max_figures_per_target,
            "label_language": label_lang,
            "note": note,
        }
        resp = client.chat.completions.create(
            model=text_model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": json.dumps(user, ensure_ascii=False)},
            ],
            temperature=temperature,
        )
        data = extract_json_object(resp.choices[0].message.content or "")
        figs = data.get("figures")
        if not isinstance(figs, list):
            continue

        local: List[FigurePlan] = []
        for it in figs:
            if not isinstance(it, dict):
                continue
            title = str(it.get("title", "")).strip()
            caption = str(it.get("caption", "")).strip()
            insert_after_heading = str(it.get("insert_after_heading", "")).strip() or heading
            prompt = str(it.get("prompt", "")).strip()
            negative_prompt = str(it.get("negative_prompt", "")).strip()
            if not title or not caption or not prompt:
                continue
            local.append(
                FigurePlan(
                    figure_id=0,
                    title=title,
                    caption=caption,
                    insert_after_heading=insert_after_heading,
                    prompt=prompt,
                    negative_prompt=negative_prompt,
                )
            )
            if len(local) >= max_figures_per_target:
                break

        for p in local:
            p.figure_id = next_global_id
            next_global_id += 1
            plans.append(p)

    if not plans:
        raise ValueError("没有得到有效的插图计划（figures 为空）")
    return plans


def insert_figures_into_ipynb(
    nb: Dict[str, Any],
    plans: List[FigurePlan],
    image_paths: Dict[int, str],
) -> Dict[str, Any]:
    """
    在 ipynb 中插入图片：
    - 默认：匹配到某个 heading 行后，在该 cell 后插入一个图片 markdown cell
    - 若命中的 cell 同时包含 “**理论背景说明**”，则把图片插入到该 cell 内部：
      默认插在 “**目标**” 之前（如果找不到则插在理论背景段落末尾）。
    """
    cells = nb.get("cells")
    if not isinstance(cells, list):
        return nb

    # 预先按 heading 分组，保持 figure_id 顺序
    by_heading: Dict[str, List[FigurePlan]] = {}
    for p in plans:
        by_heading.setdefault(p.insert_after_heading.strip(), []).append(p)
    for k in by_heading:
        by_heading[k].sort(key=lambda x: x.figure_id)

    def _make_blocks(figs: List[FigurePlan]) -> str:
        blocks: List[str] = []
        for fp in figs:
            rel = image_paths.get(fp.figure_id, "")
            blocks.extend(
                [
                    "",
                    f"![Figure {fp.figure_id}: {fp.title}]({rel})",
                    "",
                    f"*Figure {fp.figure_id}. {fp.caption}*",
                    "",
                ]
            )
        return "\n".join(blocks).strip() + "\n"

    new_cells: List[Dict[str, Any]] = []
    for c in cells:
        new_cells.append(c)
        if not isinstance(c, dict):
            continue
        if str(c.get("cell_type", "")).strip() != "markdown":
            continue
        md_raw = _cell_source_to_str(c.get("source", ""))
        md = md_raw.strip()
        if not md:
            continue

        for heading, figs in by_heading.items():
            if not re.search(rf"^\s*{re.escape(heading)}\s*$", md, flags=re.MULTILINE):
                continue

            # 1) 案例理论背景：尽量插入到同一个 cell 内（目标前）
            if re.search(r"^\s*\*\*理论背景说明\*\*\s*$", md, flags=re.MULTILINE):
                blocks_text = _make_blocks(figs)
                lines = md_raw.splitlines()
                insert_at = None
                for i, line in enumerate(lines):
                    if line.strip().startswith("**目标**"):
                        insert_at = i
                        break
                if insert_at is None:
                    # 退化：插到理论背景说明段落末尾（紧挨下一段标记）
                    for i, line in enumerate(lines):
                        if line.strip().startswith("**代码实现**"):
                            insert_at = i
                            break
                if insert_at is None:
                    insert_at = len(lines)
                lines[insert_at:insert_at] = ["", blocks_text.rstrip(), ""]
                c["source"] = "\n".join(lines).rstrip() + "\n"
                break

            # 2) 默认：在命中 cell 后插入一个图片 cell
            blocks_text = _make_blocks(figs)
            new_cells.append(
                {
                    "cell_type": "markdown",
                    "metadata": {},
                    "source": blocks_text,
                }
            )
            break

    nb["cells"] = new_cells
    return nb


def suggest_figures_with_llm(md_text: str, max_figures: int, temperature: float, label_lang: str, note: str) -> List[FigurePlan]:
    from openai import OpenAI  # type: ignore

    api_base = os.getenv("LITELLM_PROXY_API_BASE", "").strip()
    api_key = os.getenv("LITELLM_PROXY_API_KEY", "").strip()
    text_model = os.getenv("LITELLM_TEXT_MODEL", "gemini-2.5-pro").strip()
    if not api_base or not api_key:
        raise RuntimeError("缺少环境变量 LITELLM_PROXY_API_BASE / LITELLM_PROXY_API_KEY")

    client = OpenAI(api_key=api_key, base_url=api_base)

    lang_hint = (
        "图中所有文字标注使用简体中文。"
        if label_lang.lower() in {"zh", "zh-cn", "zh_cn", "zh-hans", "zh-hans-cn"}
        else f"All text labels in the figure must be in {label_lang}."
    )

    system = (
        "你是科学教程的可视化设计师。"
        "我会给你一篇 Markdown 教程（基础知识讲解）。"
        "请你找出哪些内容用图示更容易理解，并为每张图写一个高质量的“生成图片 prompt”。"
        "\n\n"
        "输出要求：\n"
        "- 必须输出严格 JSON，不要 markdown code block。\n"
        "- JSON 结构：{ \"figures\": [ ... ] }\n"
        "- figures 每项字段：\n"
        "  - figure_id: 从 1 开始递增\n"
        "  - title: 图名（短）\n"
        "  - caption: 图注（1-3 句）\n"
        "  - insert_after_heading: Markdown 中某个标题的原文（用于定位插入位置，例如 \"## 什么是电偶极矩？\"）\n"
        "  - prompt: 画图提示词（要求是清晰的科学示意图/流程图/几何图）\n"
        "  - negative_prompt: 需要避免的内容（可选）\n"
        f"- 最多给 {max_figures} 张图。\n"
        "- 图示风格建议：白底、矢量风、清晰标注、少量颜色区分、含必要坐标轴/符号。\n"
        "- 不要画人物脸或照片风格，不要写长段文字进图里，尽量用少量标签。\n"
        f"- 语言要求：{lang_hint}\n"
    )

    if not note.strip():
        note = (
            "请优先考虑：关键概念的结构/几何示意图、变量/矢量/坐标系示意、矩阵/算符关系示意、"
            "步骤流程图、单位与换算示意。避免画照片风格。"
        )

    user = {
        "max_figures": max_figures,
        "markdown": md_text,
        "label_language": label_lang,
        "note": note,
    }

    resp = client.chat.completions.create(
        model=text_model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(user, ensure_ascii=False)},
        ],
        temperature=temperature,
    )
    data = extract_json_object(resp.choices[0].message.content or "")
    figs = data.get("figures")
    if not isinstance(figs, list):
        raise ValueError(f"模型未返回 figures 列表：{data}")

    plans: List[FigurePlan] = []
    for it in figs:
        if not isinstance(it, dict):
            continue
        try:
            figure_id = int(it.get("figure_id"))
        except Exception:
            continue
        title = str(it.get("title", "")).strip()
        caption = str(it.get("caption", "")).strip()
        insert_after_heading = str(it.get("insert_after_heading", "")).strip()
        prompt = str(it.get("prompt", "")).strip()
        negative_prompt = str(it.get("negative_prompt", "")).strip()
        if not title or not caption or not insert_after_heading or not prompt:
            continue
        plans.append(
            FigurePlan(
                figure_id=figure_id,
                title=title,
                caption=caption,
                insert_after_heading=insert_after_heading,
                prompt=prompt,
                negative_prompt=negative_prompt,
            )
        )
        if len(plans) >= max_figures:
            break

    plans.sort(key=lambda x: x.figure_id)
    if not plans:
        raise ValueError(f"没有得到有效的图示计划：{data}")
    return plans


def generate_image_with_model(prompt: str, label_lang: str, negative_prompt: str = "") -> bytes:
    """
    使用图像模型生成图片，返回图片二进制（png/jpg）。
    兼容 first.py 的返回：message.images -> data:image/...;base64,...
    """
    from openai import OpenAI  # type: ignore

    api_base = os.getenv("LITELLM_PROXY_API_BASE", "").strip()
    api_key = os.getenv("LITELLM_PROXY_API_KEY", "").strip()
    image_model = os.getenv("LITELLM_IMAGE_MODEL", "gemini-3-pro-image-preview").strip()
    if not api_base or not api_key:
        raise RuntimeError("缺少环境变量 LITELLM_PROXY_API_BASE / LITELLM_PROXY_API_KEY")

    client = OpenAI(api_key=api_key, base_url=api_base)

    # 给图像模型再加一道语言约束（双保险）
    if label_lang.lower() in {"zh", "zh-cn", "zh_cn", "zh-hans", "zh-hans-cn"}:
        final_prompt = f"{prompt}\n\nAll text labels in the figure must be in Simplified Chinese."
    else:
        final_prompt = f"{prompt}\n\nAll text labels in the figure must be in {label_lang}."
    if negative_prompt:
        final_prompt = f"{final_prompt}\n\nAvoid: {negative_prompt}"

    resp = client.chat.completions.create(
        model=image_model,
        messages=[{"role": "user", "content": final_prompt}],
    )

    msg = resp.choices[0].message
    images = getattr(msg, "images", None)
    if not images:
        raise RuntimeError("图像模型未返回 images 字段（请确认代理/模型支持图像输出）")

    first = images[0]
    url = first.get("image_url", {}).get("url") if isinstance(first, dict) else None
    if not isinstance(url, str):
        raise RuntimeError("images[0].image_url.url 缺失")

    m = re.search(r"data:image/([^;]+);base64,([A-Za-z0-9+/=]+)", url)
    if not m:
        raise RuntimeError("未匹配到 base64 图片数据（期望 data:image/...;base64,...）")
    _fmt = m.group(1)
    b64 = m.group(2)
    return base64.b64decode(b64)


def insert_figures_into_markdown(md_text: str, plans: List[FigurePlan], image_paths: Dict[int, str]) -> str:
    """
    在指定 heading 后插入图片与图注。找不到 heading 则追加到文末“## 图示”章节。
    """
    lines = md_text.splitlines()
    used = set()

    def make_block(fid: int, plan: FigurePlan) -> List[str]:
        rel = image_paths.get(fid, "")
        block = [
            "",
            f"![Figure {fid}: {plan.title}]({rel})",
            "",
            f"*Figure {fid}. {plan.caption}*",
            "",
        ]
        return block

    for plan in plans:
        fid = plan.figure_id
        heading = plan.insert_after_heading
        inserted = False
        for i, line in enumerate(lines):
            if line.strip() == heading.strip():
                # 插在该标题下一行
                block = make_block(fid, plan)
                lines[i + 1 : i + 1] = block
                inserted = True
                used.add(fid)
                break
        if not inserted:
            continue

    missing = [p for p in plans if p.figure_id not in used]
    if missing:
        lines.append("")
        lines.append("## 图示")
        lines.append("")
        for p in missing:
            fid = p.figure_id
            lines.extend(make_block(fid, p))

    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    load_dotenv()

    parser = argparse.ArgumentParser(description="为 Tutorial 生成参考插图（支持 Markdown / ipynb）")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--md", default=None, help="输入 Markdown 路径（例如 Tutorial_step1_2275.md）")
    mode.add_argument("--ipynb", default=None, help="输入 ipynb 路径（例如 Tutorial_step1_step2_bundle_*.ipynb）")

    parser.add_argument("--max-figures", type=int, default=4, help="Markdown 模式：最多生成多少张插图")
    parser.add_argument("--figures-per-point", type=int, default=1, help="ipynb 模式：每个目标最多生成多少张图（核心概念/案例理论背景）")
    parser.add_argument("--label-lang", default="zh-CN", help="插图中文字语言（默认 zh-CN）")
    parser.add_argument("--note", default="", help="可选：给大模型的补充偏好（为空则用通用模板）")
    parser.add_argument("--min-score", type=float, default=0.0, help="（预留）")
    parser.add_argument("--plan-temperature", type=float, default=0.2, help="生成插图计划的温度")
    parser.add_argument("--dry-run", action="store_true", help="只生成 prompts.json，不生成图片、不改 Markdown")
    parser.add_argument("--out-ipynb", default=None, help="ipynb 模式：输出带图版本 ipynb（默认 *_with_figures.ipynb）")
    args = parser.parse_args()

    # Markdown 模式（保持旧逻辑）
    if args.md:
        md_path = Path(args.md)
        md_text = read_text(str(md_path))

        plans = suggest_figures_with_llm(
            md_text,
            max_figures=args.max_figures,
            temperature=args.plan_temperature,
            label_lang=args.label_lang,
            note=args.note,
        )

        base = md_path.with_suffix("")
        prompts_json = str(base) + "_figure_prompts.json"
        write_json(prompts_json, {"figures": [p.__dict__ for p in plans]})

        if args.dry_run:
            print(f"已生成：{prompts_json}（dry-run 未生成图片/未改 Markdown）")
            return 0

        image_paths: Dict[int, str] = {}
        for plan in plans:
            fid = plan.figure_id
            img_bytes = generate_image_with_model(plan.prompt, args.label_lang, plan.negative_prompt)
            out_img = str(base) + f"_fig{fid}.png"
            Path(out_img).write_bytes(img_bytes)
            image_paths[fid] = Path(out_img).name
            print(f"已生成图片：{out_img}")

        new_md = insert_figures_into_markdown(md_text, plans, image_paths)
        out_md = str(base) + "_with_figures.md"
        write_text(out_md, new_md)
        print(f"已生成：{out_md}")
        print(f"已生成：{prompts_json}")
        return 0

    # ipynb 模式：按结构化目标生成参考图，并可选回填 ipynb
    ipynb_path = Path(str(args.ipynb))
    nb = read_json(str(ipynb_path))
    nb_dict = nb if isinstance(nb, dict) else {}

    # 兼容旧 Step1：优先匹配 “## 知识点：...”
    points = extract_knowledge_points_from_ipynb(nb_dict)
    if points:
        plans = suggest_figures_for_knowledge_points_with_llm(
            points,
            max_figures_per_point=max(1, int(args.figures_per_point)),
            temperature=float(args.plan_temperature),
            label_lang=args.label_lang,
            note=args.note,
        )
    else:
        targets = _extract_targets_from_final_notebook_ipynb(nb_dict)
        if not targets:
            raise SystemExit("未在 ipynb 中找到可插图的目标（既没有“## 知识点：...”，也没有识别到核心概念/综合应用结构）")
        plans = suggest_figures_for_targets_with_llm(
            targets,
            max_figures_per_target=max(1, int(args.figures_per_point)),
            temperature=float(args.plan_temperature),
            label_lang=args.label_lang,
            note=args.note,
        )

    base = ipynb_path.with_suffix("")
    prompts_json = str(base) + "_figure_prompts.json"
    write_json(prompts_json, {"figures": [p.__dict__ for p in plans]})

    if args.dry_run:
        print(f"已生成：{prompts_json}（dry-run 未生成图片/未改 ipynb）")
        return 0

    # 生成图片（与 ipynb 同目录，文件名按 fig{id}.png）
    image_paths: Dict[int, str] = {}
    for plan in plans:
        fid = plan.figure_id
        img_bytes = generate_image_with_model(plan.prompt, args.label_lang, plan.negative_prompt)
        out_img = str(base) + f"_fig{fid}.png"
        Path(out_img).write_bytes(img_bytes)
        image_paths[fid] = Path(out_img).name
        print(f"已生成图片：{out_img}")

    nb2 = insert_figures_into_ipynb(nb_dict, plans, image_paths)
    out_ipynb = args.out_ipynb or (str(base) + "_with_figures.ipynb")
    write_text(out_ipynb, json.dumps(nb2, ensure_ascii=False, indent=2) + "\n")
    print(f"已生成：{out_ipynb}")
    print(f"已生成：{prompts_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

