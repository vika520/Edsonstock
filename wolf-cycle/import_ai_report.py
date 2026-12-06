#!/usr/bin/env python
"""将 Gemini / Google Docs 导出的 .docx 研报解析并写入 wolf-cycle/data/ai_reports.json。

纯标准库实现（zipfile + xml.etree.ElementTree），零第三方依赖：
- 保留标题层级（H1/H2/H3/H4）、段落内加粗 / 斜体 / 上标引用 / 超链接、有序与无序列表、完整数据表格；
- 图表 PNG 自动提取到仓库根目录 ai-reports/<id>/fig-0X.png，避免单文件 HTML 超过 Cloudflare 25MB 限制；
- 文末「引用的著作」自动拆入 references 数组，在页面底部折叠展示。

用法：
  python import_ai_report.py --docx path/to/file.docx --id 20261206-slug --date 2026-12-06 \\
      --badge 跨资产 --tags "跨资产关联,黄金 vs A股" [--short-title "..."] [--source "Gemini Deep Research"]
"""
import argparse
import datetime as dt
import json
import os
import re
import xml.etree.ElementTree as ET
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA_FILE = os.path.join(HERE, "data", "ai_reports.json")
ASSETS_DIR = os.path.join(ROOT, "ai-reports")

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
}
W = "{%s}" % NS["w"]
R = "{%s}" % NS["r"]


def _load_numbering(z):
    if "word/numbering.xml" not in z.namelist():
        return {}
    nroot = ET.fromstring(z.read("word/numbering.xml"))
    abs_fmt = {}
    for an in nroot.findall("w:abstractNum", NS):
        aid = an.attrib.get(W + "abstractNumId")
        lvls = {}
        for lv in an.findall("w:lvl", NS):
            ilvl = lv.attrib.get(W + "ilvl", "0")
            nf = lv.find("w:numFmt", NS)
            lvls[ilvl] = nf.attrib.get(W + "val") if nf is not None else "bullet"
        abs_fmt[aid] = lvls
    num_map = {}
    for n in nroot.findall("w:num", NS):
        nid = n.attrib.get(W + "numId")
        aid_el = n.find("w:abstractNumId", NS)
        if aid_el is not None:
            num_map[nid] = abs_fmt.get(aid_el.attrib.get(W + "val"), {})
    return num_map


def _load_rels(z):
    rels = {}
    if "word/_rels/document.xml.rels" not in z.namelist():
        return rels
    rroot = ET.fromstring(z.read("word/_rels/document.xml.rels"))
    for rel in rroot:
        rid = rel.attrib.get("Id")
        rtype = (rel.attrib.get("Type") or "").rsplit("/", 1)[-1]
        target = rel.attrib.get("Target") or ""
        rels[rid] = (rtype, target)
    return rels


def _extract_run(r_el, href=None):
    parts = []
    for child in r_el:
        tag = child.tag
        if tag == W + "t":
            parts.append(child.text or "")
        elif tag == W + "tab":
            parts.append("\t")
        elif tag == W + "br":
            parts.append("\n")
    text = "".join(parts)
    if not text:
        return None
    rPr = r_el.find("w:rPr", NS)
    bold = False
    italic = False
    sup = False
    if rPr is not None:
        b = rPr.find("w:b", NS)
        if b is not None and b.attrib.get(W + "val", "true") not in ("0", "false"):
            bold = True
        it = rPr.find("w:i", NS)
        if it is not None and it.attrib.get(W + "val", "true") not in ("0", "false"):
            italic = True
        va = rPr.find("w:vertAlign", NS)
        if va is not None and va.attrib.get(W + "val") == "superscript":
            sup = True
    obj = {"text": text}
    if bold:
        obj["b"] = 1
    if italic:
        obj["i"] = 1
    if sup:
        obj["sup"] = 1
    if href and "unknown_url" in href:
        href = None
    if href:
        obj["href"] = href
    return obj


def _merge_runs(runs):
    merged = []
    for r in runs:
        if not r or not r.get("text"):
            continue
        if merged:
            prev = merged[-1]
            same_style = (
                prev.get("b") == r.get("b")
                and prev.get("i") == r.get("i")
                and prev.get("sup") == r.get("sup")
                and prev.get("href") == r.get("href")
            )
            if same_style:
                prev["text"] += r["text"]
                continue
        merged.append(r)
    return merged


def _extract_para_runs(p_el, rels):
    runs = []
    for child in p_el:
        if child.tag == W + "r":
            r = _extract_run(child)
            if r:
                runs.append(r)
        elif child.tag == W + "hyperlink":
            rid = child.attrib.get(R + "id")
            href = None
            if rid and rid in rels and rels[rid][0] == "hyperlink":
                href = rels[rid][1]
            for rc in child.findall("w:r", NS):
                r = _extract_run(rc, href=href)
                if r:
                    runs.append(r)
    return _merge_runs(runs)


def _runs_text(runs):
    return "".join(r.get("text", "") for r in runs).strip()


def _parse_table(tbl_el, rels):
    rows_out = []
    for tr in tbl_el.findall("w:tr", NS):
        cells = []
        for tc in tr.findall("w:tc", NS):
            p_texts = []
            for p in tc.findall("w:p", NS):
                t = _runs_text(_extract_para_runs(p, rels))
                if t:
                    p_texts.append(t)
            cells.append("\n".join(p_texts))
        if any(c.strip() for c in cells):
            rows_out.append(cells)
    if not rows_out:
        return None
    return {"t": "table", "headers": rows_out[0], "rows": rows_out[1:]}


def parse_docx(docx_path, report_id, date_str, badge="", tags=None, short_title=None,
               source="Gemini Deep Research", source_url=None, asof=None):
    out_img_dir = os.path.join(ASSETS_DIR, report_id)
    os.makedirs(out_img_dir, exist_ok=True)

    with zipfile.ZipFile(docx_path) as z:
        rels = _load_rels(z)
        num_map = _load_numbering(z)
        root = ET.fromstring(z.read("word/document.xml"))
        body = root.find("w:body", NS)

        title = None
        blocks = []
        references = []
        toc = []
        in_refs = False
        fig_idx = 0
        sec_idx = 0
        pending_list = None  # {"t": "ul"|"ol", "items": []}

        def flush_list():
            nonlocal pending_list
            if pending_list and pending_list["items"]:
                blocks.append(pending_list)
            pending_list = None

        for child in body:
            lname = child.tag.split("}")[-1]
            if lname == "tbl":
                flush_list()
                tb = _parse_table(child, rels)
                if tb:
                    blocks.append(tb)
                continue
            if lname != "p":
                continue

            pPr = child.find("w:pPr", NS)
            style = "Normal"
            num_kind = None
            if pPr is not None:
                ps = pPr.find("w:pStyle", NS)
                if ps is not None:
                    style = ps.attrib.get(W + "val", "Normal")
                np = pPr.find("w:numPr", NS)
                if np is not None:
                    nid_el = np.find("w:numId", NS)
                    ilvl_el = np.find("w:ilvl", NS)
                    nid = nid_el.attrib.get(W + "val") if nid_el is not None else None
                    ilvl = ilvl_el.attrib.get(W + "val", "0") if ilvl_el is not None else "0"
                    fmt = (num_map.get(nid) or {}).get(ilvl, "bullet")
                    num_kind = "ol" if fmt == "decimal" else "ul"

            # Check embedded images
            blips = child.findall(".//a:blip", NS)
            img_paths = []
            for b in blips:
                rid = b.attrib.get(R + "embed")
                if rid and rid in rels and rels[rid][0] == "image":
                    target = rels[rid][1]
                    zpath = "word/" + target.lstrip("/")
                    if zpath in z.namelist():
                        fig_idx += 1
                        ext = os.path.splitext(target)[1].lower() or ".png"
                        fname = "fig-%02d%s" % (fig_idx, ext)
                        with open(os.path.join(out_img_dir, fname), "wb") as f:
                            f.write(z.read(zpath))
                        img_paths.append("ai-reports/%s/%s" % (report_id, fname))

            runs = _extract_para_runs(child, rels)
            text = _runs_text(runs)

            # Detect references section
            if style in ("Heading2", "Heading3", "Heading4") and ("引用的著作" in text or "参考文献" in text):
                flush_list()
                in_refs = True
                continue

            if in_refs:
                if text:
                    href = next((r["href"] for r in runs if r.get("href")), None)
                    if not href:
                        m = re.search(r"https?://\S+", text)
                        if m:
                            href = m.group(0).rstrip(".,;)")
                    if href and "unknown_url" in href:
                        continue
                    clean_txt = text
                    if href and clean_txt.endswith(href):
                        clean_txt = clean_txt[: -len(href)].rstrip(" ,，、:-")
                    if clean_txt.strip() == "unknown_url":
                        continue
                    references.append({"text": clean_txt or href, "href": href})
                continue

            if img_paths:
                flush_list()
                for sp in img_paths:
                    blocks.append({"t": "img", "src": sp, "alt": "图表 %d" % fig_idx})

            if not text:
                continue

            if style == "Heading1" and title is None:
                flush_list()
                title = text
                continue

            if style in ("Heading2", "Heading3", "Heading4"):
                flush_list()
                sec_idx += 1
                sid = "sec-%d" % sec_idx
                lvl = int(style[-1])
                blocks.append({"t": "h%d" % lvl, "id": sid, "text": text})
                if lvl in (2, 3):
                    toc.append({"id": sid, "level": lvl, "text": text})
                continue

            if num_kind:
                if pending_list and pending_list["t"] == num_kind:
                    pending_list["items"].append(runs)
                else:
                    flush_list()
                    pending_list = {"t": num_kind, "items": [runs]}
                continue

            flush_list()
            blocks.append({"t": "p", "runs": runs})

        flush_list()

    if not title:
        title = short_title or report_id

    # Build digest from first narrative paragraph, stripping superscript citation numbers
    lead_paras = ["".join(r.get("text", "") for r in b["runs"] if not r.get("sup")).strip()
                  for b in blocks if b["t"] == "p"]
    digest = lead_paras[0] if lead_paras else ""
    if len(digest) > 340:
        cut = digest.rfind("。", 0, 340)
        if cut < 120:
            cut = digest.find("。", 120, 420)
        digest = digest[: cut + 1] if cut >= 120 else digest[:335] + "…"

    chars = sum(len(_runs_text(b["runs"])) for b in blocks if b["t"] == "p")
    chars += sum(len(b["text"]) for b in blocks if b["t"] in ("h2", "h3", "h4"))
    chars += sum(sum(len(_runs_text(it)) for it in b["items"]) for b in blocks if b["t"] in ("ul", "ol"))
    chars += sum(
        sum(len(c) for c in b["headers"]) + sum(sum(len(c) for c in r) for r in b["rows"])
        for b in blocks if b["t"] == "table"
    )
    tables_n = sum(1 for b in blocks if b["t"] == "table")
    figs_n = sum(1 for b in blocks if b["t"] == "img")

    d_obj = dt.date.fromisoformat(date_str)
    report = {
        "id": report_id,
        "date": date_str,
        "asof": asof or date_str.replace("-", ""),
        "yearMonth": "%d.%02d" % (d_obj.year, d_obj.month),
        "dayNum": "%02d" % d_obj.day,
        "badge": badge or "深度研报",
        "title": title,
        "shortTitle": short_title or title,
        "source": source,
        "sourceUrl": source_url,
        "tags": tags or [],
        "digest": digest,
        "stats": {
            "chars": chars,
            "tables": tables_n,
            "figures": figs_n,
            "refs": len(references),
        },
        "toc": toc,
        "blocks": blocks,
        "references": references,
    }
    return report


def upsert_report(report):
    if os.path.isfile(DATA_FILE):
        with open(DATA_FILE, encoding="utf-8") as f:
            db = json.load(f)
    else:
        db = {"meta": {}, "reports": []}
    reps = [r for r in (db.get("reports") or []) if r.get("id") != report["id"]]
    reps.append(report)
    reps.sort(key=lambda r: (r.get("date") or "", r.get("id") or ""), reverse=True)
    db["reports"] = reps
    db["meta"] = {
        "updatedAt": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "count": len(reps),
        "latest": reps[0]["date"] if reps else None,
        "note": "AI 深度专题研报（全文、数据表、配图与参考文献），按发布日期倒序排列；不构成投资建议。",
    }
    raw = json.dumps(db, ensure_ascii=False, separators=(",", ":"))
    if "</script" in raw.lower():
        raw = re.sub(r"</script", "<\\/script", raw, flags=re.I)
    os.makedirs(os.path.dirname(DATA_FILE), exist_ok=True)
    tmp = DATA_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(raw)
    os.replace(tmp, DATA_FILE)
    print("saved:", DATA_FILE, "| reports:", len(reps), "| size:", round(len(raw) / 1024, 1), "KB")
    print("  id:", report["id"], "| title:", report["title"])
    print("  stats:", report["stats"], "| toc:", len(report["toc"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--docx", required=True)
    ap.add_argument("--id", required=True)
    ap.add_argument("--date", required=True, help="YYYY-MM-DD")
    ap.add_argument("--asof", default=None)
    ap.add_argument("--badge", default="深度研报")
    ap.add_argument("--short-title", default=None)
    ap.add_argument("--source", default="Gemini Deep Research")
    ap.add_argument("--source-url", default=None)
    ap.add_argument("--tags", default="")
    args = ap.parse_args()
    tags = [t.strip() for t in args.tags.split(",") if t.strip()]
    rep = parse_docx(
        args.docx,
        report_id=args.id,
        date_str=args.date,
        badge=args.badge,
        tags=tags,
        short_title=args.short_title,
        source=args.source,
        source_url=args.source_url,
        asof=args.asof,
    )
    upsert_report(rep)


if __name__ == "__main__":
    main()
