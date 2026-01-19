#!/usr/bin/env python3
"""
一键生成最终 Tutorial（只输入 problem_ids）。

流水线（函数级调用，不依赖 shell 脚本）：
1) MySQL: 通过 MySQL_connect.py 查询 problems 表，生成 problems_*.json
2) mixcall+QA: 调用 mixcall_by_problem_id.py 的函数生成 mixcall_qa_by_problem_ids_*.json
3) rerank: 调用 rerank_mixcall_qa_by_problem_ids.py 的函数做 LLM 相关度打分，生成 *_reranked.json
4) Step1: 调用 Tutorial.py 的函数生成 Step1 ipynb
5) Step2: 调用 Tutorial_step2.py 的函数生成 Step2 ipynb（并引用 Step1 内容）
6) Merge: 调用 merge_step1_step2_notebooks.py 的函数合并 Step1+Step2
7) Figures: 调用 add_tutorial_illustrations.py 的函数为最终 Notebook 插图，生成 *_with_figures.ipynb

依赖环境变量（建议写入 /Users/dp/project/.env）：
  - MYSQL_DB_HOST / MYSQL_DB_USER / MYSQL_DB_PASSWORD
  - (可选) MYSQL_DB_DATABASE (默认 test_tools) / MYSQL_DB_PORT (默认 3306)
  - LITERATURE_API_BASE_URL / LITERATURE_API_AUTH_TOKEN
  - LITELLM_PROXY_API_BASE / LITELLM_PROXY_API_KEY
  - (可选) LITELLM_MODEL / LITELLM_RERANK_MODEL / LITELLM_TUTORIAL_MODEL / LITELLM_TEXT_MODEL / LITELLM_IMAGE_MODEL
"""

from __future__ import annotations

import argparse
import asyncio
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from dotenv import load_dotenv


PROJECT_DIR = Path("/Users/dp/project")


def _read_json(path: str) -> Any:
    import json

    return json.loads(Path(path).read_text(encoding="utf-8"))


def _write_json(path: str, obj: Any) -> None:
    import json

    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _slug_ids(ids: Sequence[int]) -> str:
    ids = sorted({int(x) for x in ids})
    if not ids:
        return "empty"
    if len(ids) == 1:
        return str(ids[0])
    return f"{ids[0]}-{ids[-1]}_{len(ids)}"


def _ensure_single_tool_key(problems: Sequence[Dict[str, Any]]) -> Tuple[str, str]:
    tool_keys = set()
    tool_names = set()
    for p in problems:
        if not isinstance(p, dict):
            continue
        tkey = str(p.get("tool_unique_key", "")).strip()
        tname = str(p.get("tool_name", "")).strip()
        if tkey:
            tool_keys.add(tkey)
        if tname:
            tool_names.add(tname)
    if len(tool_keys) != 1:
        raise SystemExit(f"这组 problem_ids 不是同一工具集：tool_unique_key={sorted(tool_keys)}")
    tool_key = sorted(tool_keys)[0]
    tool_name = sorted(tool_names)[0] if tool_names else tool_key
    return tool_key, tool_name


def export_problems_from_mysql(*, problem_ids: Sequence[int], out_json: str, database: str, port: int) -> List[Dict[str, Any]]:
    from MySQL_connect import close_connection, connect_to_database, query_problems_by_ids  # type: ignore

    host = os.getenv("MYSQL_DB_HOST", "").strip()
    user = os.getenv("MYSQL_DB_USER", "").strip()
    password = os.getenv("MYSQL_DB_PASSWORD", "").strip()
    if not host or not user or not password:
        raise SystemExit("缺少 MYSQL_DB_HOST / MYSQL_DB_USER / MYSQL_DB_PASSWORD 环境变量")

    conn = connect_to_database(host, user, password, database, port)
    if not conn:
        raise SystemExit("MySQL 连接失败（请检查环境变量/网络/数据库权限）")

    try:
        rows = query_problems_by_ids(conn, list(problem_ids))
        if not isinstance(rows, list) or not rows:
            raise SystemExit(f"未从 MySQL 取到 problems：ids={list(problem_ids)}")
        _write_json(out_json, rows)
        return rows
    finally:
        close_connection(conn)


async def build_mixcall_qa_bundle(
    *,
    problems: List[Dict[str, Any]],
    problem_ids: Sequence[int],
    mixcall_url: str,
    include_content: bool,
    language: str,
    topn: int,
    llm_temperature: float,
    k: int,
    page: int,
    page_size: int,
    text_max_chars: int,
    qa_count: int,
    qa_page: int,
    qa_max_variations: int,
    write_per_id_files: bool,
) -> Dict[str, Any]:
    from mixcall_by_problem_id import process_one_problem  # type: ignore

    auth_token = os.getenv("LITERATURE_API_AUTH_TOKEN", "").strip()
    if not auth_token:
        raise SystemExit("缺少 LITERATURE_API_AUTH_TOKEN（用于 mixcall 鉴权）")

    ids = sorted({int(x) for x in problem_ids})
    by_id: Dict[str, Any] = {}
    for pid in ids:
        try:
            by_id[str(pid)] = await process_one_problem(
                problems=problems,
                problem_id=int(pid),
                mixcall_url=str(mixcall_url),
                auth_token=auth_token,
                topn=int(topn),
                llm_temperature=float(llm_temperature),
                k=int(k),
                language=str(language),
                include_content=bool(include_content),
                mixcall_page=int(page),
                mixcall_page_size=int(page_size),
                text_max_chars=int(text_max_chars),
                qa_count=int(qa_count),
                qa_page=int(qa_page),
                qa_max_variations=int(qa_max_variations),
                write_per_id_files=bool(write_per_id_files),
            )
        except Exception as e:
            by_id[str(pid)] = {"error": str(e)}

    return {
        "meta": {
            "ids": ids,
            "mixcall_url": mixcall_url,
            "include_content": bool(include_content),
            "language": language,
            "topn": int(topn),
            "qa": {"count": int(qa_count), "page": int(qa_page), "max_variations": int(qa_max_variations)},
        },
        "by_id": by_id,
    }


def rerank_bundle(
    *,
    in_bundle: Dict[str, Any],
    ids: Optional[Sequence[int]],
    min_score: int,
    mixcall_max: int,
    qa_max: int,
    max_chars: int,
    batch_size: int,
    temperature: float,
) -> Dict[str, Any]:
    import rerank_mixcall_qa_by_problem_ids as rr  # type: ignore

    api_base = os.getenv("LITELLM_PROXY_API_BASE", "").strip()
    api_key = os.getenv("LITELLM_PROXY_API_KEY", "").strip()
    model = os.getenv("LITELLM_RERANK_MODEL", "gemini-2.5-pro").strip()
    if not api_base or not api_key:
        raise SystemExit("缺少 LITELLM_PROXY_API_BASE / LITELLM_PROXY_API_KEY（用于 rerank）")

    by_id = in_bundle.get("by_id") if isinstance(in_bundle, dict) else None
    if not isinstance(by_id, dict):
        raise SystemExit("mixcall/qa bundle 结构不符合预期：缺少 by_id dict")

    ids_filter: Optional[set[str]] = None
    if ids:
        ids_filter = set(str(int(x)) for x in ids)

    min_score = max(1, min(10, int(min_score)))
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
        mixcall_cands = rr.collect_mixcall_candidates(entry, max_items=int(mixcall_max), max_chars=int(max_chars))
        qa_cands = rr.collect_qa_candidates(entry, max_items=int(qa_max), max_chars=int(max_chars))
        all_cands = mixcall_cands + qa_cands

        scores = rr.llm_rerank(
            model=model,
            api_base=api_base,
            api_key=api_key,
            temperature=float(temperature),
            query=query,
            candidates=all_cands,
            batch_size=int(batch_size),
        )

        def _decorate(c: rr.Candidate) -> Dict[str, Any]:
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
        mixcall_kept.sort(key=lambda x: int(x.get("llm_relevance_score") or 0), reverse=True)
        qa_kept.sort(key=lambda x: int(x.get("llm_relevance_score") or 0), reverse=True)

        entry["llm_rerank"] = {
            "model": model,
            "min_score": min_score,
            "mixcall": {"candidates_total": len(mixcall_scored), "kept": mixcall_kept},
            "qa": {"candidates_total": len(qa_scored), "kept": qa_kept},
        }

        processed += 1

    out = dict(in_bundle)
    out["meta"] = dict(out.get("meta") or {})
    out["meta"]["llm_rerank"] = {
        "model": model,
        "min_score": min_score,
        "processed_problems": processed,
    }
    out["by_id"] = by_id
    return out


def build_step1_ipynb(*, reranked_json_path: str, out_ipynb: str, llm_rerank_min_score: int, temperature: float) -> str:
    import Tutorial as step1  # type: ignore

    api_base = os.getenv("LITELLM_PROXY_API_BASE", "").strip()
    api_key = os.getenv("LITELLM_PROXY_API_KEY", "").strip()
    model = os.getenv("LITELLM_MODEL", "gemini-2.5-pro").strip()
    if not api_base or not api_key:
        raise SystemExit("缺少 LITELLM_PROXY_API_BASE / LITELLM_PROXY_API_KEY（用于 Step1）")

    bundle = step1.read_json(reranked_json_path)
    by_id = bundle.get("by_id") if isinstance(bundle, dict) else None
    if not isinstance(by_id, dict):
        raise SystemExit(f"Step1 输入 JSON 结构不符合预期：{reranked_json_path}")

    tool_label = step1._extract_tool_label_from_bundle(by_id)  # noqa: SLF001
    wiki_refs, qa_refs, _stats = step1._collect_bundle_refs_from_llm_rerank(  # noqa: SLF001
        bundle=bundle,
        llm_min_score=int(llm_rerank_min_score),
        mixcall_max_items_total=60,
        mixcall_max_chars_each=2500,
        qa_max_problems_total=20,
        qa_max_problem_chars=2500,
        qa_max_solution_chars=2200,
    )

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
                "thumbnail": step1._truncate(str(p.get("thumbnail", "")).strip(), 800),  # noqa: SLF001
                "problem": step1._truncate(str(p.get("problem", "")).strip(), 3500),  # noqa: SLF001
            }
        )

    nb_spec = step1.generate_step1_notebook_bundle_with_llm(
        tool_label=tool_label,
        problem_set=problem_set,
        wiki_refs=wiki_refs,
        qa_refs=qa_refs,
        model=model,
        api_base=api_base,
        api_key=api_key,
        temperature=float(temperature),
    )

    title = str(nb_spec.get("title", "")).strip() or "基础知识学习"
    cells = nb_spec.get("cells")
    if not isinstance(cells, list) or not cells:
        raise SystemExit("Step1 输出的 notebook cells 为空或不是 list")

    cells = step1._append_reference_links_module(cells, bundle)  # noqa: SLF001
    nb = step1._make_notebook(cells=cells, title=title)  # noqa: SLF001
    step1.write_ipynb(out_ipynb, nb)
    return out_ipynb


def build_step2_ipynb(
    *,
    tool_unique_key: str,
    problems_json_path: str,
    retrieval_bundle_json_path: str,
    step1_ipynb_path: str,
    out_ipynb: str,
    temperature: float,
    max_problems: int,
) -> str:
    import Tutorial_step2 as step2  # type: ignore

    api_base = os.getenv("LITELLM_PROXY_API_BASE", "").strip()
    api_key = os.getenv("LITELLM_PROXY_API_KEY", "").strip()
    model = os.getenv("LITELLM_TUTORIAL_MODEL", "gemini-3-pro-preview").strip()
    if not api_base or not api_key:
        raise SystemExit("缺少 LITELLM_PROXY_API_BASE / LITELLM_PROXY_API_KEY（用于 Step2）")

    base_url = os.getenv("LITERATURE_API_BASE_URL", "").strip()
    auth_token = os.getenv("LITERATURE_API_AUTH_TOKEN", "").strip()
    if not base_url or not auth_token:
        raise SystemExit("缺少 LITERATURE_API_BASE_URL / LITERATURE_API_AUTH_TOKEN（用于 tool_detail_api）")

    problems_all = step2.read_json(problems_json_path)
    tool_key, tool_name, problem_set = step2._collect_problem_set_from_problems_file(  # noqa: SLF001
        problems=problems_all,
        tool_unique_key=str(tool_unique_key),
        include_problem_ids=None,
        max_problems=int(max_problems),
    )

    step1_background = step2.read_ipynb_markdown_text(step1_ipynb_path, max_chars=12000)

    retrieval_bundle = step2.read_json(retrieval_bundle_json_path)
    per_problem_background: Dict[str, Any] = {}
    for pr in problem_set:
        try:
            pid = int(pr.get("problem_id"))
        except Exception:
            continue
        per_problem_background[str(pid)] = step2._build_per_problem_background_from_bundle(  # noqa: SLF001
            retrieval_bundle,
            pid,
            mixcall_min_score=0.6,
            mixcall_max_items=3,
            mixcall_max_chars_each=900,
            qa_max_items=3,
            qa_max_problem_chars=900,
            qa_max_solution_chars=800,
        )

    tool_detail = step2.tool_detail_api(tool_key, base_url=base_url, auth_token=auth_token)
    tool_tutorial_refs = step2.build_tool_tutorial_refs(tool_detail, max_entries=8, max_chars_each=2500)
    tool_summary = step2._tool_summary_from_detail(tool_detail)  # noqa: SLF001

    part1 = step2.generate_tutorial_part1_cells_with_llm(
        model=model,
        api_base=api_base,
        api_key=api_key,
        temperature=float(temperature),
        tool_unique_key=tool_key,
        tool_name=tool_name,
        tool_detail=tool_detail,
        tool_tutorial_refs=tool_tutorial_refs,
        problems=problem_set,
    )
    title = str(part1.get("title", "")).strip() or f"工具教程：{tool_name or tool_key}"
    part1_cells = part1.get("cells")
    if not isinstance(part1_cells, list) or not part1_cells:
        raise SystemExit("Step2 Part1 输出 cells 为空或不是 list")

    # 兜底：确保主标题下有 3-4 句工具集概括（基于 tool_detail）
    part1_cells = step2.ensure_title_cell_has_tool_overview(
        cells=part1_cells,
        tool_name=tool_name,
        tool_summary=tool_summary,
        model=model,
        api_base=api_base,
        api_key=api_key,
        temperature=float(temperature),
    )

    part1_ref_text = step2._cells_to_compact_text(part1_cells, max_chars=16000)  # noqa: SLF001

    part2 = step2.generate_tutorial_part2_cells_with_llm(
        model=model,
        api_base=api_base,
        api_key=api_key,
        temperature=float(temperature),
        tool_unique_key=tool_key,
        tool_name=tool_name,
        problems=problem_set,
        part1_reference_text=part1_ref_text,
        step1_background=step1_background,
        per_problem_background=per_problem_background,
    )
    part2_cells = part2.get("cells")
    if not isinstance(part2_cells, list) or not part2_cells:
        raise SystemExit("Step2 Part2 输出 cells 为空或不是 list")

    cells = list(part1_cells) + list(part2_cells)
    cells = step2._append_survey_module(cells)  # noqa: SLF001
    nb = step2._make_notebook(cells=cells, title=title)  # noqa: SLF001
    step2.write_ipynb(out_ipynb, nb)
    return out_ipynb


def merge_step1_step2(*, step1_ipynb: str, step2_ipynb: str, out_ipynb: str) -> str:
    import merge_step1_step2_notebooks as m  # type: ignore

    nb1 = m.read_json(step1_ipynb)
    nb2 = m.read_json(step2_ipynb)
    if not isinstance(nb1, dict) or not isinstance(nb2, dict):
        raise SystemExit("step1/step2 不是合法 ipynb JSON（应为 dict）")

    cells1 = nb1.get("cells")
    cells2 = nb2.get("cells")
    if not isinstance(cells1, list) or not isinstance(cells2, list):
        raise SystemExit("step1/step2 缺少 cells list")

    new_cells1: List[Dict[str, Any]] = []
    for c in cells1:
        if not isinstance(c, dict):
            continue
        cc = dict(c)
        if str(cc.get("cell_type", "")).strip() == "markdown":
            text = m._cell_source_to_str(cc.get("source", ""))  # noqa: SLF001
            m._set_cell_source(cc, m.downgrade_markdown_headings(text, level_delta=1))  # noqa: SLF001
        new_cells1.append(cc)

    insert_at = m.find_insertion_index(cells2, heading="## 导入工具集")
    merged_cells: List[Dict[str, Any]] = []
    merged_cells.extend(cells2[:insert_at])
    merged_cells.extend(new_cells1)
    merged_cells.extend(cells2[insert_at:])

    nb_out = dict(nb2)
    nb_out["cells"] = merged_cells
    m.write_json(out_ipynb, nb_out)
    return out_ipynb


def add_figures_to_final_ipynb(
    *,
    in_ipynb: str,
    out_ipynb: str,
    figures_per_point: int,
    plan_temperature: float,
    label_lang: str,
    note: str,
) -> str:
    import add_tutorial_illustrations as ill  # type: ignore

    nb = ill.read_json(in_ipynb)
    nb_dict = nb if isinstance(nb, dict) else {}
    targets = ill._extract_targets_from_final_notebook_ipynb(nb_dict)  # noqa: SLF001
    if not targets:
        raise SystemExit("未在最终 ipynb 中找到可插图的目标（未识别到核心概念/综合应用结构）")

    plans = ill.suggest_figures_for_targets_with_llm(
        targets,
        max_figures_per_target=max(1, int(figures_per_point)),
        temperature=float(plan_temperature),
        label_lang=str(label_lang),
        note=str(note),
    )

    base = Path(in_ipynb).with_suffix("")
    prompts_json = str(base) + "_figure_prompts.json"
    ill.write_json(prompts_json, {"figures": [p.__dict__ for p in plans]})

    image_paths: Dict[int, str] = {}
    for plan in plans:
        fid = plan.figure_id
        img_bytes = ill.generate_image_with_model(plan.prompt, str(label_lang), plan.negative_prompt)
        out_img = str(base) + f"_fig{fid}.png"
        Path(out_img).write_bytes(img_bytes)
        image_paths[fid] = Path(out_img).name

    nb2 = ill.insert_figures_into_ipynb(nb_dict, plans, image_paths)
    ill.write_json(out_ipynb, nb2)
    return out_ipynb


def main() -> int:
    load_dotenv()

    parser = argparse.ArgumentParser(description="一键从 problem_ids 生成最终 Tutorial（含插图）")
    parser.add_argument("--problem-ids", nargs="+", type=int, required=True, help="输入 problem_ids（例如 --problem-ids 2275 2276）")
    parser.add_argument("--out-dir", default=str(PROJECT_DIR), help="输出目录（默认 /Users/dp/project）")

    # MySQL
    parser.add_argument("--mysql-db", default=os.getenv("MYSQL_DB_DATABASE", "test_tools"), help="MySQL 数据库名（默认 test_tools 或 env MYSQL_DB_DATABASE）")
    parser.add_argument("--mysql-port", type=int, default=int(os.getenv("MYSQL_DB_PORT", "3306")), help="MySQL 端口（默认 3306 或 env MYSQL_DB_PORT）")

    # mixcall + QA
    parser.add_argument("--mixcall-url", default=os.getenv("MIXCALL_URL", "https://literature-sage.test.bohrium.com/api/v1/wiki_v2/article/hybrid"))
    parser.add_argument("--mixcall-language", default="zh-CN")
    parser.add_argument("--mixcall-topn", type=int, default=4)
    parser.add_argument("--mixcall-llm-temperature", type=float, default=0.0)
    parser.add_argument("--mixcall-k", type=int, default=200)
    parser.add_argument("--mixcall-page", type=int, default=1)
    parser.add_argument("--mixcall-page-size", type=int, default=10)
    parser.add_argument("--mixcall-text-max-chars", type=int, default=1200)
    parser.add_argument("--qa-count", type=int, default=30)
    parser.add_argument("--qa-page", type=int, default=1)
    parser.add_argument("--qa-max-variations", type=int, default=20)

    # rerank
    parser.add_argument("--rerank-min-score", type=int, default=8, help="LLM rerank 阈值（1-10，默认 8）")
    parser.add_argument("--rerank-mixcall-max", type=int, default=20)
    parser.add_argument("--rerank-qa-max", type=int, default=20)
    parser.add_argument("--rerank-max-chars", type=int, default=1800)
    parser.add_argument("--rerank-batch-size", type=int, default=8)
    parser.add_argument("--rerank-temperature", type=float, default=0.0)

    # Step1/Step2
    parser.add_argument("--step1-temperature", type=float, default=0.2)
    parser.add_argument("--step2-temperature", type=float, default=0.2)
    parser.add_argument("--max-problems", type=int, default=10, help="进入 Step2 Notebook 的最多题目数（默认 10）")

    # figures
    parser.add_argument("--figures-per-point", type=int, default=1)
    parser.add_argument("--figures-plan-temperature", type=float, default=0.2)
    parser.add_argument("--figures-label-lang", default="en")
    parser.add_argument("--figures-note", default="")

    args = parser.parse_args()

    out_dir = Path(str(args.out_dir)).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    problem_ids = sorted({int(x) for x in args.problem_ids})
    ids_slug = _slug_ids(problem_ids)

    # 1) MySQL -> problems json
    problems_json = str(out_dir / f"problems_{ids_slug}.json")
    problems = export_problems_from_mysql(problem_ids=problem_ids, out_json=problems_json, database=str(args.mysql_db), port=int(args.mysql_port))
    tool_key, _tool_name = _ensure_single_tool_key(problems)

    # 2) mixcall+qa -> bundle json
    mixcall_bundle_json = str(out_dir / f"mixcall_qa_by_problem_ids_{tool_key}_{ids_slug}.json")
    mixcall_bundle = asyncio.run(
        build_mixcall_qa_bundle(
            problems=problems,
            problem_ids=problem_ids,
            mixcall_url=str(args.mixcall_url),
            include_content=True,  # 该流程默认需要正文用于 rerank/写作
            language=str(args.mixcall_language),
            topn=int(args.mixcall_topn),
            llm_temperature=float(args.mixcall_llm_temperature),
            k=int(args.mixcall_k),
            page=int(args.mixcall_page),
            page_size=int(args.mixcall_page_size),
            text_max_chars=int(args.mixcall_text_max_chars),
            qa_count=int(args.qa_count),
            qa_page=int(args.qa_page),
            qa_max_variations=int(args.qa_max_variations),
            write_per_id_files=False,
        )
    )
    _write_json(mixcall_bundle_json, mixcall_bundle)

    # 3) rerank -> reranked json
    reranked_json = str(out_dir / f"mixcall_qa_by_problem_ids_{tool_key}_{ids_slug}_reranked.json")
    reranked_bundle = rerank_bundle(
        in_bundle=mixcall_bundle,
        ids=problem_ids,
        min_score=int(args.rerank_min_score),
        mixcall_max=int(args.rerank_mixcall_max),
        qa_max=int(args.rerank_qa_max),
        max_chars=int(args.rerank_max_chars),
        batch_size=int(args.rerank_batch_size),
        temperature=float(args.rerank_temperature),
    )
    _write_json(reranked_json, reranked_bundle)

    # 4) Step1 ipynb
    step1_ipynb = str(out_dir / f"Tutorial_step1_bundle_{tool_key}_reranked{int(args.rerank_min_score)}_{ids_slug}.ipynb")
    build_step1_ipynb(
        reranked_json_path=reranked_json,
        out_ipynb=step1_ipynb,
        llm_rerank_min_score=int(args.rerank_min_score),
        temperature=float(args.step1_temperature),
    )

    # 5) Step2 ipynb
    step2_ipynb = str(out_dir / f"Tutorial_step2_bundle_{tool_key}_{ids_slug}.ipynb")
    build_step2_ipynb(
        tool_unique_key=tool_key,
        problems_json_path=problems_json,
        retrieval_bundle_json_path=mixcall_bundle_json,
        step1_ipynb_path=step1_ipynb,
        out_ipynb=step2_ipynb,
        temperature=float(args.step2_temperature),
        max_problems=int(args.max_problems),
    )

    # 6) Merge
    merged_ipynb = str(out_dir / f"Tutorial_step1_step2_bundle_{tool_key}_{ids_slug}.ipynb")
    merge_step1_step2(step1_ipynb=step1_ipynb, step2_ipynb=step2_ipynb, out_ipynb=merged_ipynb)

    # 7) Figures
    final_ipynb = str(out_dir / f"Tutorial_final_{tool_key}_{ids_slug}_with_figures.ipynb")
    add_figures_to_final_ipynb(
        in_ipynb=merged_ipynb,
        out_ipynb=final_ipynb,
        figures_per_point=int(args.figures_per_point),
        plan_temperature=float(args.figures_plan_temperature),
        label_lang=str(args.figures_label_lang),
        note=str(args.figures_note),
    )

    print("\n========== 完成 ==========")
    print(f"problems json: {problems_json}")
    print(f"mixcall+qa:    {mixcall_bundle_json}")
    print(f"reranked:      {reranked_json}")
    print(f"step1:         {step1_ipynb}")
    print(f"step2:         {step2_ipynb}")
    print(f"merged:        {merged_ipynb}")
    print(f"FINAL:         {final_ipynb}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

