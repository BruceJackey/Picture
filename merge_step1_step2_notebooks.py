#!/usr/bin/env python3
"""
把 Step1（基础知识学习，带图）嵌入到 Step2（代码教程）里，生成最终 Notebook。

需求：
- Step1 的标题统一“降一级”（# -> ##，## -> ###，以此类推），使其与 Step2 的二级标题同级
- Step1 内容插入到 Step2 中，位置建议在“## 导入工具集”之前

示例：
python3 /Users/dp/project/merge_step1_step2_notebooks.py \
  --step1 /Users/dp/project/Tutorial_step1_bundle_pyscf_pyscf_reranked8_with_figures.ipynb \
  --step2 /Users/dp/project/Tutorial_step2_bundle_pyscf_pyscf.ipynb \
  --out  /Users/dp/project/Tutorial_final_pyscf_pyscf.ipynb
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional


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


def _set_cell_source(cell: Dict[str, Any], text: str) -> None:
    # 统一用 str，Cursor 也能正常识别
    cell["source"] = text


def downgrade_markdown_headings(md: str, level_delta: int = 1) -> str:
    """
    将 Markdown 标题整体降一级：
      # -> ##, ## -> ### ...
    """
    if level_delta <= 0:
        return md

    out_lines: List[str] = []
    for line in (md or "").splitlines():
        m = re.match(r"^(#{1,6})(\s+.*)$", line)
        if not m:
            out_lines.append(line)
            continue
        hashes, rest = m.group(1), m.group(2)
        new_level = min(6, len(hashes) + level_delta)
        out_lines.append("#" * new_level + rest)
    return "\n".join(out_lines) + ("\n" if md.endswith("\n") else "")


def find_insertion_index(step2_cells: List[Dict[str, Any]], heading: str = "## 导入工具集") -> int:
    """
    找到包含指定 heading 的 markdown cell 的位置（插入到其前面）。
    找不到则插入到开头标题 cell 之后。
    """
    for i, c in enumerate(step2_cells):
        if not isinstance(c, dict):
            continue
        if str(c.get("cell_type", "")).strip() != "markdown":
            continue
        text = _cell_source_to_str(c.get("source", ""))
        if re.search(rf"^\s*{re.escape(heading)}\s*$", text, flags=re.MULTILINE):
            return i
    return 1 if len(step2_cells) >= 1 else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Merge Step1 ipynb into Step2 ipynb")
    parser.add_argument("--step1", required=True, help="Step1 ipynb（with_figures）路径")
    parser.add_argument("--step2", required=True, help="Step2 ipynb 路径")
    parser.add_argument("--out", required=True, help="输出最终合并 ipynb 路径")
    parser.add_argument("--insert-before", default="## 导入工具集", help="插入点：在该二级标题出现前插入 Step1（默认：## 导入工具集）")
    args = parser.parse_args()

    nb1 = read_json(args.step1)
    nb2 = read_json(args.step2)
    if not isinstance(nb1, dict) or not isinstance(nb2, dict):
        raise SystemExit("step1/step2 不是合法 ipynb JSON（应为 dict）")

    cells1 = nb1.get("cells")
    cells2 = nb2.get("cells")
    if not isinstance(cells1, list) or not isinstance(cells2, list):
        raise SystemExit("step1/step2 缺少 cells list")

    # Step1 标题整体降一级（只处理 markdown cell）
    new_cells1: List[Dict[str, Any]] = []
    for c in cells1:
        if not isinstance(c, dict):
            continue
        cc = dict(c)
        if str(cc.get("cell_type", "")).strip() == "markdown":
            text = _cell_source_to_str(cc.get("source", ""))
            _set_cell_source(cc, downgrade_markdown_headings(text, level_delta=1))
        new_cells1.append(cc)

    insert_at = find_insertion_index(cells2, heading=str(args.insert_before))

    merged_cells: List[Dict[str, Any]] = []
    merged_cells.extend(cells2[:insert_at])
    merged_cells.extend(new_cells1)
    merged_cells.extend(cells2[insert_at:])

    nb_out = dict(nb2)
    nb_out["cells"] = merged_cells

    write_json(args.out, nb_out)
    print(f"已生成：{args.out}")
    print(f"插入位置：index={insert_at}（before: {args.insert_before}）")
    print(f"Step1 cells: {len(new_cells1)}, Step2 cells: {len(cells2)}, merged: {len(merged_cells)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

