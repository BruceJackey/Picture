#!/usr/bin/env python3
"""
使用大模型（默认 gemini-2.5-pro）对教程 ipynb 做“排版重整”（内容不变）：
- 代码 cell 完全不改（逐字符保持 source 不变）
- 仅重排/美化 markdown：段落、要点、强调、图像+图注的 figure 结构
- 在标题后插入（或更新）一个全局 CSS 样式 cell，统一字体/颜色/图片宽度等

依赖环境变量（建议写入 .env）：
  - LITELLM_PROXY_API_BASE
  - LITELLM_PROXY_API_KEY
可选：
  - LITELLM_TEXT_MODEL（默认 gemini-2.5-pro）

用法：
  python3 /Users/dp/project/relayout_notebook_with_llm.py \
    --in-ipynb  /Users/dp/project/Tutorial_step1_step2_bundle_pyscf_pyscf_with_figures.ipynb \
    --out-ipynb /Users/dp/project/Tutorial_step1_step2_bundle_pyscf_pyscf_with_figures_relayout.ipynb \
    --max-img-width 920
"""

from __future__ import annotations

import argparse
import json
import os
import re
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from dotenv import load_dotenv


STYLE_MARKER = "dp-notebook-style-v2-llm"


def read_json(path: str) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path: str, obj: Any) -> None:
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _cell_source_to_str(src: Any) -> str:
    if src is None:
        return ""
    if isinstance(src, str):
        return src
    if isinstance(src, list):
        return "".join(str(x) for x in src)
    return str(src)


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
        # 常见失败：字符串内出现未转义反斜杠/换行
        def _sanitize_json_like(s: str) -> str:
            out: List[str] = []
            in_str = False
            esc = False
            i = 0
            while i < len(s):
                ch = s[i]
                if not in_str:
                    if ch == '"':
                        in_str = True
                    out.append(ch)
                    i += 1
                    continue
                if esc:
                    if ch in ['"', "\\", "/", "b", "f", "n", "r", "t"]:
                        out.append(ch)
                        esc = False
                        i += 1
                        continue
                    if ch == "u":
                        if i + 4 < len(s) and re.match(r"[0-9a-fA-F]{4}", s[i + 1 : i + 5] or ""):
                            out.append("u")
                            out.append(s[i + 1 : i + 5])
                            i += 5
                            esc = False
                            continue
                        out.append("\\u")
                        esc = False
                        i += 1
                        continue
                    out.append("\\\\")
                    out.append(ch)
                    esc = False
                    i += 1
                    continue
                if ch == "\\":
                    out.append("\\")
                    esc = True
                    i += 1
                    continue
                if ch == '"':
                    in_str = False
                    out.append(ch)
                    i += 1
                    continue
                if ch == "\n":
                    out.append("\\n")
                    i += 1
                    continue
                if ch == "\r":
                    out.append("\\r")
                    i += 1
                    continue
                if ch == "\t":
                    out.append("\\t")
                    i += 1
                    continue
                out.append(ch)
                i += 1
            if esc:
                out.append("\\\\")
            return "".join(out)

        return json.loads(_sanitize_json_like(raw))


@dataclass
class MarkdownCell:
    index: int
    source: str


def _collect_cells(nb: Dict[str, Any]) -> Tuple[List[MarkdownCell], List[int]]:
    cells = nb.get("cells")
    if not isinstance(cells, list):
        raise ValueError("ipynb 结构异常：cells 不是 list")
    md_cells: List[MarkdownCell] = []
    code_indices: List[int] = []
    for i, c in enumerate(cells):
        if not isinstance(c, dict):
            continue
        ctype = str(c.get("cell_type", "")).strip()
        if ctype == "markdown":
            md_cells.append(MarkdownCell(index=i, source=_cell_source_to_str(c.get("source", ""))))
        elif ctype == "code":
            code_indices.append(i)
    return md_cells, code_indices


def _minimal_style_skeleton(max_img_width_px: int) -> str:
    """
    兜底样式（仅在模型没给 style_cell_source 时使用）。
    注意：不把任何“默认模板”喂给模型，避免干扰模型自主排版。
    """
    return (
        f"<!-- {STYLE_MARKER}: do not remove -->\n"
        "<style>\n"
        f"/* {STYLE_MARKER} (fallback) */\n"
        f".text_cell_render img,.jp-RenderedHTMLCommon img {{ max-width:{int(max_img_width_px)}px; width:100%; height:auto; }}\n"
        "</style>\n"
    )


def _build_prompts(*, max_img_width_px: int) -> Tuple[str, str]:
    system = (
        "你是一名面向科研人员的 Jupyter Notebook 教程排版编辑（Scientific Tutorial Typesetter）。"
        "你的任务是：在不改变教程内容含义的前提下，优化 Notebook 的排版与可读性，使要点突出、结构清晰、视觉风格统一。"
        "\n\n"
        "硬性约束（必须遵守）：\n"
        "1) 禁止改动任何 code cell 的源码（逐字符保持一致，包括空格与换行；也不要改 execution_count / outputs）。\n"
        "2) 禁止改变文字内容的事实与逻辑：不得增删关键信息、不得改写结论、不得引入新知识；仅允许排版级调整（颜色、字体、行距、分段、列表、加粗、引用块、figure 结构）。\n"
        "3) 图片路径必须保持不变（png 文件名不变）。\n"
        "4) 只输出严格 JSON，不要 markdown code block，不要解释文字。\n"
    )

    user = (
        "我会给你一个 Notebook 的 markdown cells 列表（含原始 index）。请你输出一个 JSON：\n"
        "{\n"
        '  "style_cell_source": "<!-- marker -->\\n<style>...</style>\\n",\n'
        '  "markdown_updates": [ {"index": 3, "source": "..."}, ... ]\n'
        "}\n\n"
        "要求：\n"
        f"- 你必须提供一个全局 CSS 样式 cell（style_cell_source），用于科研风格排版；图片最大宽度 {int(max_img_width_px)}px。\n"
        "- markdown_updates 必须覆盖我提供的所有 markdown cell index（一一对应），不允许漏。\n"
        "- 对每个案例的 **理论背景说明** 用 blockquote 或 callout 风格突出，但不改变语义。\n"
        "- 将形如：\n"
        "  ![Figure X: 标题](some.png)\\n\\n*Figure X. 图注*\\n\n"
        "  变为 HTML figure（保持内容不变，路径不变）：\n"
        f'  <figure style=\"text-align:center\">\\n'
        f'    <img src=\"some.png\" style=\"max-width:{int(max_img_width_px)}px;width:100%;height:auto;\"/>\\n'
        f'    <figcaption style=\"font-size:0.95em;color:#555\">Figure X. 图注</figcaption>\\n'
        f"  </figure>\n"
        "- 不要改标题层级（# / ## / ### / #### 保持不变）。\n"
        "- 重点突出：关键术语加粗、长段落适度拆分、列表更清晰。\n"
        "\n"
        "下面是输入 markdown cells：\n"
    )
    return system, user


def relayout_with_llm(
    *,
    model: str,
    temperature: float,
    max_img_width_px: int,
    markdown_cells: List[MarkdownCell],
) -> Dict[str, Any]:
    from openai import OpenAI  # type: ignore

    api_base = os.getenv("LITELLM_PROXY_API_BASE", "").strip()
    api_key = os.getenv("LITELLM_PROXY_API_KEY", "").strip()
    if not api_base or not api_key:
        raise SystemExit("缺少环境变量 LITELLM_PROXY_API_BASE / LITELLM_PROXY_API_KEY")

    client = OpenAI(api_key=api_key, base_url=api_base)

    system, user_prefix = _build_prompts(max_img_width_px=max_img_width_px)
    payload = {
        "max_img_width_px": int(max_img_width_px),
        "markdown_cells": [{"index": c.index, "source": c.source} for c in markdown_cells],
        "output_contract": {
            "style_cell_source": "string",
            "markdown_updates": [{"index": "int", "source": "string"}],
        },
    }

    resp = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user_prefix + json.dumps(payload, ensure_ascii=False)},
        ],
        temperature=float(temperature),
    )
    return extract_json_object(resp.choices[0].message.content or "")


def _upsert_style_cell(nb: Dict[str, Any], style_source: str, insert_at: int = 1) -> Dict[str, Any]:
    cells = nb.get("cells")
    if not isinstance(cells, list):
        raise ValueError("ipynb 结构异常：cells 不是 list")

    # 已存在则替换
    for i, c in enumerate(cells):
        if not isinstance(c, dict):
            continue
        if str(c.get("cell_type", "")).strip() != "markdown":
            continue
        md = _cell_source_to_str(c.get("source", ""))
        if STYLE_MARKER in md:
            c["source"] = style_source
            return nb

    # 否则插入
    insert_at = max(0, min(int(insert_at), len(cells)))
    cells.insert(
        insert_at,
        {"cell_type": "markdown", "metadata": {}, "id": uuid.uuid4().hex[:8], "source": style_source},
    )
    nb["cells"] = cells
    return nb


def apply_updates_preserve_code(
    nb: Dict[str, Any],
    *,
    style_cell_source: str,
    markdown_updates: List[Dict[str, Any]],
    max_img_width_px: int,
) -> Dict[str, Any]:
    cells = nb.get("cells")
    if not isinstance(cells, list):
        raise ValueError("ipynb 结构异常：cells 不是 list")

    # style_cell_source 兜底：若模型没给，使用最小骨架（不影响“模型自主排版”）
    style_cell_source = (style_cell_source or "").strip() or _minimal_style_skeleton(max_img_width_px)
    if STYLE_MARKER not in style_cell_source:
        # 强制加 marker，便于下次 upsert
        style_cell_source = f"<!-- {STYLE_MARKER}: do not remove -->\n" + style_cell_source

    updates_map: Dict[int, str] = {}
    for it in markdown_updates or []:
        try:
            idx = int(it.get("index"))
        except Exception:
            continue
        src = it.get("source", "")
        if not isinstance(src, str):
            src = json.dumps(src, ensure_ascii=False)
        updates_map[idx] = src

    # 校验：必须覆盖所有 markdown cell
    md_indices = [i for i, c in enumerate(cells) if isinstance(c, dict) and str(c.get("cell_type", "")).strip() == "markdown"]
    missing = [i for i in md_indices if i not in updates_map]
    if missing:
        raise ValueError(f"模型 markdown_updates 未覆盖所有 markdown cell，缺少 index：{missing[:30]}")

    # 先更新 markdown cells（不动 code）
    for i in md_indices:
        c = cells[i]
        if not isinstance(c, dict):
            continue
        c["source"] = updates_map[i]

    nb = _upsert_style_cell(nb, style_source=style_cell_source, insert_at=1)
    nb["cells"] = cells
    return nb


def assert_code_cells_unchanged(nb_before: Dict[str, Any], nb_after: Dict[str, Any]) -> None:
    """
    只校验 code cell 不被改动。
    允许插入/更新额外的 markdown 样式 cell（因此 cells 总数可能变化）。
    """
    c1 = nb_before.get("cells")
    c2 = nb_after.get("cells")
    if not isinstance(c1, list) or not isinstance(c2, list):
        raise ValueError("ipynb 结构异常：cells 不是 list")

    def _collect_code_cells(cells: List[Any]) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for c in cells:
            if not isinstance(c, dict):
                continue
            if str(c.get("cell_type", "")).strip() != "code":
                continue
            out.append(c)
        return out

    codes_before = _collect_code_cells(c1)
    codes_after = _collect_code_cells(c2)
    if len(codes_before) != len(codes_after):
        raise ValueError("排版后 code cell 数量发生变化（不允许）")

    for i, (a, b) in enumerate(zip(codes_before, codes_after)):
        if a.get("source") != b.get("source"):
            raise ValueError(f"第 {i} 个 code cell 的 source 被修改（不允许）")
        if a.get("execution_count") != b.get("execution_count"):
            raise ValueError(f"第 {i} 个 code cell 的 execution_count 被修改（不允许）")
        if a.get("outputs") != b.get("outputs"):
            raise ValueError(f"第 {i} 个 code cell 的 outputs 被修改（不允许）")


def main() -> int:
    load_dotenv()

    parser = argparse.ArgumentParser(description="用大模型对 ipynb 做科研风格排版（内容不变，code 不改）")
    parser.add_argument("--in-ipynb", required=True, help="输入 ipynb 路径")
    parser.add_argument("--out-ipynb", required=True, help="输出 ipynb 路径")
    parser.add_argument("--model", default=os.getenv("LITELLM_TEXT_MODEL", "gemini-2.5-pro"), help="模型名（默认 gemini-2.5-pro）")
    parser.add_argument("--temperature", type=float, default=0.2, help="排版温度（默认 0.2）")
    parser.add_argument("--max-img-width", type=int, default=920, help="图片最大宽度 px（默认 920）")
    parser.add_argument("--dry-run", action="store_true", help="只生成 llm 输出 JSON，不写 ipynb")
    args = parser.parse_args()

    nb = read_json(str(args.in_ipynb))
    if not isinstance(nb, dict):
        raise SystemExit("输入不是合法 ipynb（顶层不是 dict）")

    md_cells, _code_indices = _collect_cells(nb)
    if not md_cells:
        raise SystemExit("未找到任何 markdown cell，无法排版")

    llm_out = relayout_with_llm(
        model=str(args.model).strip(),
        temperature=float(args.temperature),
        max_img_width_px=int(args.max_img_width),
        markdown_cells=md_cells,
    )

    # 持久化模型输出，便于 debug
    debug_json = str(Path(args.out_ipynb).with_suffix("")) + "_llm_layout.json"
    write_json(debug_json, llm_out)

    if args.dry_run:
        print(f"已生成：{debug_json}（dry-run 未写入 ipynb）")
        return 0

    style_cell_source = str(llm_out.get("style_cell_source", "") or "")
    markdown_updates = llm_out.get("markdown_updates")
    if not isinstance(markdown_updates, list):
        raise SystemExit("模型输出缺少 markdown_updates（或不是 list）")

    nb_after = json.loads(json.dumps(nb, ensure_ascii=False))  # 深拷贝
    nb_after = apply_updates_preserve_code(
        nb_after,
        style_cell_source=style_cell_source,
        markdown_updates=markdown_updates,
        max_img_width_px=int(args.max_img_width),
    )

    assert_code_cells_unchanged(nb, nb_after)
    write_json(str(args.out_ipynb), nb_after)
    print(f"已生成：{args.out_ipynb}")
    print(f"已生成：{debug_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

