#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import html
import json
from collections import Counter
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any


def stable_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def pretty(value: Any) -> str:
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2)
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def inline_diff(old: Any, new: Any) -> tuple[str, str]:
    """Render escaped, character-level before/after fragments with inline highlights."""
    before = pretty(old)
    after = pretty(new)
    before_parts: list[str] = []
    after_parts: list[str] = []
    matcher = SequenceMatcher(None, before, after, autojunk=False)
    for tag, old_start, old_end, new_start, new_end in matcher.get_opcodes():
        old_text = html.escape(before[old_start:old_end])
        new_text = html.escape(after[new_start:new_end])
        if tag == "equal":
            before_parts.append(old_text)
            after_parts.append(new_text)
        elif tag == "delete":
            before_parts.append(
                f"<span class='diff-chunk diff-remove' title='删除片段'>{old_text}</span>"
            )
        elif tag == "insert":
            after_parts.append(
                f"<span class='diff-chunk diff-add' title='新增片段'>{new_text}</span>"
            )
        else:
            before_parts.append(
                f"<span class='diff-chunk diff-remove' title='替换前'>{old_text}</span>"
            )
            after_parts.append(
                f"<span class='diff-chunk diff-add' title='替换后'>{new_text}</span>"
            )
    return "".join(before_parts), "".join(after_parts)


def classify(change: dict[str, Any]) -> str:
    old = change.get("old")
    new = change.get("new")
    if change.get("field") == "<row>" and old == "<missing>":
        return "create"
    if change.get("field") in ("<row>", "<deleted>") and new == "<deleted>":
        return "delete"
    return "update"


def review_payload(result: dict[str, Any]) -> dict[str, Any]:
    plan = result.get("plan") or {}
    changes = list(plan.get("changes") or [])
    normalized = [
        {
            "table": item.get("table"),
            "row_id": int(item.get("row_id")),
            "field": item.get("field"),
            "field_id": str(item.get("field_id") or ""),
            "old": item.get("old"),
            "new": item.get("new"),
            "kind": classify(item),
        }
        for item in changes
        if item.get("effective", True)
    ]
    normalized.sort(
        key=lambda item: (
            str(item["table"]),
            int(item["row_id"]),
            str(item["field"]),
            str(item["field_id"]),
        )
    )
    digest = hashlib.sha256(stable_json(normalized).encode("utf-8")).hexdigest()
    return {
        "review_id": digest[:16],
        "sha256": digest,
        "project": plan.get("project") or {},
        "changes": normalized,
        "counts": dict(Counter(item["kind"] for item in normalized)),
        "tables": sorted({str(item["table"]) for item in normalized}),
        "row_count": len({(item["table"], item["row_id"]) for item in normalized}),
        "schema_changes": 0,
        "schema_guard": "row-data-only",
    }


def render(payload: dict[str, Any], summary: str, source: Path, result_path: Path) -> str:
    groups: list[str] = []
    change_index = 0
    for table_name in payload["tables"]:
        table_changes = [
            item for item in payload["changes"] if str(item["table"]) == table_name
        ]
        table_counts = Counter(item["kind"] for item in table_changes)
        table_row_count = len({item["row_id"] for item in table_changes})
        rows: list[str] = []
        for item in table_changes:
            change_index += 1
            kind = item["kind"]
            before_html, after_html = inline_diff(item["old"], item["new"])
            rows.append(
                "<tr class='change-row {kind}' data-table='{table}' data-kind='{kind}' "
                "data-search='{search}'>"
                "<td class='index'>{index}</td>"
                "<td><strong>Row {row_id}</strong></td>"
                "<td><strong>{field}</strong><div class='muted'>{field_id}</div></td>"
                "<td class='before'><pre>{before}</pre></td>"
                "<td class='after'><pre>{after}</pre></td>"
                "<td><span class='badge {kind}'>{kind}</span></td>"
                "</tr>".format(
                    index=change_index,
                    table=html.escape(table_name),
                    row_id=item["row_id"],
                    field=html.escape(str(item["field"])),
                    field_id=html.escape(str(item["field_id"])),
                    before=before_html,
                    after=after_html,
                    kind=kind,
                    search=html.escape(
                        " ".join(
                            [
                                table_name,
                                str(item["row_id"]),
                                str(item["field"]),
                                str(item["field_id"]),
                                pretty(item["old"]),
                                pretty(item["new"]),
                            ]
                        ).lower()
                    ),
                )
            )
        groups.append(
            "<details class='table-group' data-table='{table}'>"
            "<summary>"
            "<span class='chevron' aria-hidden='true'></span>"
            "<span class='table-title'>{table}</span>"
            "<span class='table-stats'>共 <strong>{total}</strong> 项变化 · "
            "<strong>{row_count}</strong> 条记录"
            "<span class='stat update'>修改 {update}</span>"
            "<span class='stat create'>新增 {create}</span>"
            "<span class='stat delete'>删除 {delete}</span>"
            "</span>"
            "</summary>"
            "<div class='table-wrap'>"
            "<table>"
            "<thead><tr><th>#</th><th>Row</th><th>字段</th><th>修改前</th><th>修改后</th><th>类型</th></tr></thead>"
            "<tbody>{rows}</tbody>"
            "</table>"
            "</div>"
            "</details>".format(
                table=html.escape(table_name),
                total=len(table_changes),
                row_count=table_row_count,
                update=table_counts.get("update", 0),
                create=table_counts.get("create", 0),
                delete=table_counts.get("delete", 0),
                rows="".join(rows),
            )
        )
    count = len(payload["changes"])
    counts = payload["counts"]
    options = "".join(
        f"<option value='{html.escape(table)}'>{html.escape(table)}</option>"
        for table in payload["tables"]
    )
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>GDData 提交前对比 - {html.escape(payload["review_id"])}</title>
<style>
:root {{ color-scheme: dark; --bg:#15171a; --panel:#202329; --line:#343842; --text:#e8eaed;
--muted:#9aa0aa; --red:#3b2024; --green:#163928; --blue:#3d78d8;
--inline-red:#a43f4b; --inline-green:#168957; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:var(--bg); color:var(--text); font:14px/1.45 "Segoe UI","Microsoft YaHei",sans-serif; }}
header {{ position:sticky; top:0; z-index:3; background:#17191deF; backdrop-filter:blur(12px); border-bottom:1px solid var(--line); padding:18px 24px; }}
h1 {{ margin:0 0 6px; font-size:21px; }}
.meta,.muted {{ color:var(--muted); font-size:12px; }}
.cards {{ display:flex; gap:10px; flex-wrap:wrap; margin-top:14px; }}
.card {{ background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:8px 12px; min-width:120px; }}
.card b {{ display:block; font-size:20px; }}
.guard {{ border-color:#3a704f; }}
  .toolbar {{ display:flex; gap:10px; padding:14px 24px; border-bottom:1px solid var(--line); position:sticky; top:157px; z-index:2; background:var(--bg); }}
  input,select,button {{ background:#202329; color:var(--text); border:1px solid var(--line); border-radius:6px; padding:8px 10px; }}
  button {{ cursor:pointer; white-space:nowrap; }}
  button:hover {{ border-color:#5b6473; background:#292d35; }}
  input {{ min-width:320px; flex:1; }}
  main {{ padding:18px 24px 32px; }}
  .table-group {{ margin-bottom:12px; border:1px solid var(--line); border-radius:9px; overflow:hidden; background:var(--panel); }}
  .table-group[hidden] {{ display:none; }}
  .table-group summary {{ display:flex; align-items:center; gap:10px; min-height:52px; padding:12px 16px; cursor:pointer; list-style:none; user-select:none; }}
  .table-group summary::-webkit-details-marker {{ display:none; }}
  .table-group summary:hover {{ background:#272b32; }}
  .chevron {{ width:9px; height:9px; border-right:2px solid var(--muted); border-bottom:2px solid var(--muted); transform:rotate(-45deg); transition:transform .15s ease; }}
  .table-group[open] .chevron {{ transform:rotate(45deg); }}
  .table-title {{ font-size:16px; font-weight:700; min-width:220px; }}
  .table-stats {{ display:flex; align-items:center; gap:8px; flex-wrap:wrap; color:var(--muted); }}
  .stat {{ display:inline-block; padding:2px 7px; border-radius:10px; font-size:11px; }}
  .stat.update {{ background:#293f60; color:#b9d5ff; }}
  .stat.create {{ background:#1c4d34; color:#a8e7c4; }}
  .stat.delete {{ background:#5c2930; color:#ffc0c6; }}
  .table-wrap {{ overflow:auto; border-top:1px solid var(--line); }}
  table {{ width:100%; border-collapse:separate; border-spacing:0; table-layout:fixed; }}
  th {{ background:#252932; text-align:left; padding:10px; border-bottom:1px solid var(--line); }}
  td {{ vertical-align:top; border-bottom:1px solid var(--line); padding:10px; }}
  th:nth-child(1),td.index {{ width:48px; }}
  th:nth-child(2) {{ width:10%; }} th:nth-child(3) {{ width:16%; }} th:nth-child(6) {{ width:80px; }}
  pre {{ margin:0; white-space:pre-wrap; word-break:break-word; font:12px/1.5 Consolas,"Microsoft YaHei Mono",monospace; }}
  .before {{ background:var(--red); }} .after {{ background:var(--green); }}
  .diff-chunk {{ display:inline; padding:1px 2px; border-radius:3px; color:#fff; font-weight:700;
    box-decoration-break:clone; -webkit-box-decoration-break:clone; }}
  .diff-remove {{ background:var(--inline-red); text-decoration:line-through; text-decoration-thickness:1px; }}
  .diff-add {{ background:var(--inline-green); }}
  .diff-legend {{ display:flex; align-items:center; gap:8px; margin-left:auto; color:var(--muted); font-size:12px; }}
  .diff-legend .diff-chunk {{ font-size:11px; }}
  .badge {{ display:inline-block; padding:3px 7px; border-radius:10px; font-size:11px; text-transform:uppercase; }}
  .badge.create {{ background:#216b42; }} .badge.update {{ background:#325a94; }} .badge.delete {{ background:#8b3841; }}
  .empty {{ padding:50px; text-align:center; color:var(--muted); }}
  @media (max-width:900px) {{
    .toolbar {{ flex-wrap:wrap; position:static; }}
    input {{ min-width:100%; }}
    .table-title {{ min-width:0; }}
    .table-group summary {{ align-items:flex-start; }}
  }}
</style>
</head>
<body>
<header>
  <h1>GDData 提交前左右对比</h1>
  <div>{html.escape(summary)}</div>
  <div class="meta">Review ID: <strong>{payload["review_id"]}</strong> · 生成时间：{datetime.now().astimezone().isoformat(timespec="seconds")}</div>
  <div class="meta">计划：{html.escape(str(source))} · 预检：{html.escape(str(result_path))}</div>
  <div class="cards">
    <div class="card"><span>变更字段/行</span><b>{count}</b></div>
    <div class="card"><span>涉及记录</span><b>{payload["row_count"]}</b></div>
    <div class="card"><span>新增</span><b>{counts.get("create",0)}</b></div>
    <div class="card"><span>修改</span><b>{counts.get("update",0)}</b></div>
    <div class="card"><span>删除</span><b>{counts.get("delete",0)}</b></div>
    <div class="card guard"><span>表/字段元结构变更</span><b>0</b></div>
  </div>
</header>
<div class="toolbar">
  <input id="search" placeholder="搜索表、Row ID、字段、字段ID或值">
  <select id="tableFilter"><option value="">全部表</option>{options}</select>
  <select id="kindFilter"><option value="">全部类型</option><option value="create">新增</option><option value="update">修改</option><option value="delete">删除</option></select>
  <button id="expandAll" type="button">展开全部</button>
  <button id="collapseAll" type="button">折叠全部</button>
  <div class="diff-legend">
    <span class="diff-chunk diff-remove">修改前差异</span>
    <span class="diff-chunk diff-add">修改后差异</span>
  </div>
</div>
<main>
{"".join(groups)}
<div id="empty" class="empty" hidden>没有匹配的变更</div>
</main>
<script>
const search=document.getElementById('search'), tableFilter=document.getElementById('tableFilter'),
kindFilter=document.getElementById('kindFilter'), empty=document.getElementById('empty'),
expandAll=document.getElementById('expandAll'), collapseAll=document.getElementById('collapseAll');
function applyFilters(){{
  const q=search.value.trim().toLowerCase(), table=tableFilter.value, kind=kindFilter.value;
  let visible=0;
  const filtering=Boolean(q||table||kind);
  document.querySelectorAll('.table-group').forEach(group=>{{
    let groupVisible=0;
    group.querySelectorAll('.change-row').forEach(row=>{{
      const show=(!q||row.dataset.search.includes(q))&&(!table||row.dataset.table===table)&&(!kind||row.dataset.kind===kind);
      row.hidden=!show;
      if(show) groupVisible++;
    }});
    group.hidden=groupVisible===0;
    if(filtering&&groupVisible>0) group.open=true;
    visible+=groupVisible;
  }});
  empty.hidden=visible!==0;
}}
[search,tableFilter,kindFilter].forEach(el=>el.addEventListener('input',applyFilters));
expandAll.addEventListener('click',()=>document.querySelectorAll('.table-group:not([hidden])').forEach(group=>group.open=true));
collapseAll.addEventListener('click',()=>document.querySelectorAll('.table-group').forEach(group=>group.open=false));
</script>
</body></html>"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a side-by-side GDData pre-submit review.")
    parser.add_argument("--result-json", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--summary", required=True)
    args = parser.parse_args()

    result = json.loads(args.result_json.read_text(encoding="utf-8-sig"))
    if result.get("applied"):
        raise ValueError("pre-submit review requires a dry-run result with applied=false")
    payload = review_payload(result)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(render(payload, args.summary, args.source, args.result_json), encoding="utf-8")
    manifest = args.output.with_suffix(".review.json")
    manifest.write_text(
        json.dumps(
            {
                **payload,
                "summary": args.summary,
                "source": str(args.source),
                "result_json": str(args.result_json),
                "html": str(args.output),
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"html": str(args.output), "manifest": str(manifest), **payload}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
