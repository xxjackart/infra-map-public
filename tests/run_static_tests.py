#!/usr/bin/env python3
"""Static regression checks for the infra-map v7 Architecture Atlas artifact.

Stdlib only. Parses docs/index.html, checks the DOM contract, geometry,
assets, metadata, print/reduced-motion CSS, README/QA contracts and scans
published text for sensitive literals and em dashes. Exits 1 on failure.
"""

from __future__ import annotations

import json
import re
import struct
import sys
from collections import Counter, defaultdict
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
INDEX = DOCS / "index.html"
MAP_JS = DOCS / "map.js"
README = ROOT / "README.md"
QA = ROOT / "QA.md"
PACKAGE = ROOT / "package.json"

CANVAS_W = 1320
CANVAS_H = 744
ALLOWED_EXTERNAL_PREFIXES = (
    "https://github.com/xxjackart/infra-map-public",
    "https://xxjackart.github.io/infra-map-public/",
)

EXPECTED_NODES = [
    ("human", "surfaces", 1, "Human"),
    ("workspace", "surfaces", 2, "Workspace"),
    ("surfaces", "surfaces", 3, "Daily surfaces"),
    ("agenthub", "agency", 1, "Agent hub"),
    ("tools", "agency", 2, "Tool fabric"),
    ("gate", "agency", 3, "Decision gate"),
    ("rag", "intelligence", 1, "RAG workspace"),
    ("vector", "intelligence", 2, "Vector index"),
    ("local", "intelligence", 3, "Local inference"),
    ("models", "intelligence", 4, "External model APIs"),
    ("sources", "automation", 1, "Sources"),
    ("workflow", "automation", 2, "Workflow engine"),
    ("records", "automation", 3, "Systems of record"),
    ("identity", "trust", 1, "Identity mesh"),
    ("edge", "trust", 2, "Controlled edge"),
    ("secrets", "trust", 3, "Secrets broker"),
    ("dns", "trust", 4, "Recursive DNS"),
    ("observability", "trust", 5, "Observability"),
    ("recovery", "trust", 6, "Recovery"),
]

EXPECTED_LAYERS = ["surfaces", "agency", "intelligence", "automation", "trust"]
BAND_CENTERS = {"surfaces": 80, "agency": 222, "intelligence": 364, "automation": 506, "trust": 652}
BAND_RANGES = {"surfaces": (24, 136), "agency": (166, 278), "intelligence": (308, 420), "automation": (450, 562), "trust": (592, 712)}

EXPECTED_EDGES = [
    ("human-agenthub", "human", "agenthub", "flow"),
    ("human-workspace", "human", "workspace", "flow"),
    ("agenthub-tools", "agenthub", "tools", "flow"),
    ("agenthub-gate", "agenthub", "gate", "flow"),
    ("gate-human", "gate", "human", "flow"),
    ("agenthub-local", "agenthub", "local", "flow"),
    ("agenthub-models", "agenthub", "models", "boundary"),
    ("rag-agenthub", "rag", "agenthub", "flow"),
    ("rag-vector", "rag", "vector", "flow"),
    ("workflow-rag", "workflow", "rag", "flow"),
    ("workflow-vector", "workflow", "vector", "flow"),
    ("sources-workflow", "sources", "workflow", "flow"),
    ("workflow-records", "workflow", "records", "flow"),
    ("tools-records", "tools", "records", "flow"),
    ("tools-workflow", "tools", "workflow", "flow"),
    ("workflow-surfaces", "workflow", "surfaces", "flow"),
]

VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}


class Element:
    __slots__ = ("tag", "attrs", "children", "text")

    def __init__(self, tag: str, attrs: dict[str, str]) -> None:
        self.tag = tag
        self.attrs = attrs
        self.children: list[Element] = []
        self.text = ""

    def iter(self):
        yield self
        for child in self.children:
            yield from child.iter()

    def all_text(self) -> str:
        parts = [self.text]
        for child in self.children:
            parts.append(child.all_text())
        return " ".join(part for part in parts if part)

    def classes(self) -> list[str]:
        return self.attrs.get("class", "").split()


class TreeParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Element("#root", {})
        self.stack = [self.root]
        self.doctype = ""
        self.style_chunks: list[str] = []
        self.script_chunks: list[str] = []
        self.external_scripts: list[str] = []

    def handle_decl(self, decl: str) -> None:
        if decl.lower().startswith("doctype"):
            self.doctype = decl

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {key: (value if value is not None else "") for key, value in attrs}
        element = Element(tag, attr_map)
        self.stack[-1].children.append(element)
        if tag not in VOID_TAGS:
            self.stack.append(element)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {key: (value if value is not None else "") for key, value in attrs}
        self.stack[-1].children.append(Element(tag, attr_map))

    def handle_endtag(self, tag: str) -> None:
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break

    def handle_data(self, data: str) -> None:
        current = self.stack[-1]
        current.text += data
        if current.tag == "style":
            self.style_chunks.append(data)
        elif current.tag == "script":
            self.script_chunks.append(data)


def parse_tree(html: str) -> TreeParser:
    parser = TreeParser()
    parser.feed(html)
    parser.close()
    return parser


def parse_px(value: str, name: str) -> float:
    match = re.search(rf"--{name}:\s*([0-9.]+)px", value)
    if not match:
        raise AssertionError(f"missing inline custom property --{name}: {value!r}")
    return float(match.group(1))


def braced_block(text: str, marker: str) -> str:
    start = text.find(marker)
    if start < 0:
        raise AssertionError(f"missing CSS block: {marker}")
    opening = text.find("{", start)
    depth = 0
    for index in range(opening, len(text)):
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
            if depth == 0:
                return text[opening + 1 : index]
    raise AssertionError(f"unterminated CSS block: {marker}")


class Checker:
    def __init__(self) -> None:
        self.passed = 0
        self.failures: list[tuple[str, str]] = []

    def check(self, name: str, fn) -> None:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            detail = str(exc) or exc.__class__.__name__
            self.failures.append((name, detail))
            print(f"[FAIL] {name} :: {detail}")
        else:
            self.passed += 1
            print(f"[PASS] {name}")


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def main() -> int:
    raw_html = INDEX.read_text(encoding="utf-8")
    raw_map = MAP_JS.read_text(encoding="utf-8")
    raw_readme = README.read_text(encoding="utf-8")
    raw_qa = QA.read_text(encoding="utf-8")
    raw_notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    raw_package = PACKAGE.read_text(encoding="utf-8")
    parser = parse_tree(raw_html)
    elements = list(parser.root.iter())
    css = "\n".join(parser.style_chunks)
    body_text = " ".join(parser.root.all_text().split())

    def by_class(name: str) -> list[Element]:
        return [el for el in elements if name in el.classes()]

    def by_attr(name: str) -> list[Element]:
        return [el for el in elements if name in el.attrs]

    node_elements = [el for el in elements if el.tag == "button" and "node" in el.classes() and "data-node" in el.attrs]
    edge_elements = [el for el in elements if el.tag == "path" and "edge" in el.classes()]
    checker = Checker()

    # ------------------------------------------------------------- document
    def document_contract() -> None:
        expect(parser.doctype.lower() == "doctype html", "missing HTML5 doctype")
        html_el = [el for el in elements if el.tag == "html"]
        expect(len(html_el) == 1, "expected exactly one <html>")
        expect(html_el[0].attrs.get("lang") == "en", "html lang must be en")
        expect("no-js" in html_el[0].attrs.get("class", ""), "html must start with no-js class")
        ids = [el.attrs["id"] for el in elements if "id" in el.attrs]
        duplicates = [key for key, count in Counter(ids).items() if count > 1]
        expect(not duplicates, f"duplicate ids: {duplicates}")
        id_set = set(ids)
        for el in elements:
            for attr in ("aria-labelledby", "aria-describedby"):
                for ref in el.attrs.get(attr, "").split():
                    expect(ref in id_set, f"{attr} references missing id {ref!r}")
        required = {
            "top", "hero-title", "atlas", "atlas-title", "atlas-shell", "atlas-viewport",
            "atlas-reset", "atlas-status", "atlas-detail", "detail-icon", "detail-kicker",
            "detail-title", "detail-description", "detail-tools", "detail-boundary",
            "detail-failure", "detail-prev", "detail-next", "flow", "flow-title",
            "decisions", "decisions-title", "stack", "stack-title", "boundary", "boundary-title"
        }
        missing = sorted(required - id_set)
        expect(not missing, f"missing required ids: {missing}")
        expect(any(el.tag == "a" and el.attrs.get("class") == "skip" and el.attrs.get("href") == "#top" for el in elements), "skip link missing")
        expect(any(el.tag == "main" and el.attrs.get("id") == "top" for el in elements), "main #top missing")
        for el in elements:
            if el.tag == "button":
                expect(el.attrs.get("type") == "button", f"button without type=button: {el.all_text()[:40]!r}")
            if el.tag == "img":
                expect(el.attrs.get("alt") is not None, "img without alt attribute")

    checker.check("HTML document skeleton, ids and accessible references", document_contract)

    def meta_contract() -> None:
        metas = {el.attrs.get("name") or el.attrs.get("property"): el.attrs.get("content", "") for el in elements if el.tag == "meta" and (el.attrs.get("name") or el.attrs.get("property"))}
        expect(metas.get("viewport") == "width=device-width, initial-scale=1", "viewport meta mismatch")
        expect(metas.get("color-scheme") == "dark", "color-scheme meta mismatch")
        expect(metas.get("theme-color") == "#060d12", "theme-color meta mismatch")
        expect("Architecture Atlas" in metas.get("og:title", ""), "og:title missing Atlas")
        expect(metas.get("og:url") == "https://xxjackart.github.io/infra-map-public/", "og:url mismatch")
        expect(metas.get("og:image") == "https://xxjackart.github.io/infra-map-public/social-preview.png", "og:image mismatch")
        expect((metas.get("og:image:width"), metas.get("og:image:height")) == ("1200", "630"), "og:image dimensions mismatch")
        expect("Architecture Atlas cover" in metas.get("og:image:alt", ""), "og:image:alt missing")
        expect(metas.get("twitter:card") == "summary_large_image", "twitter card mismatch")
        expect(metas.get("twitter:image", "").endswith("/social-preview.png"), "twitter:image mismatch")
        expect(metas.get("description", "") != "" and len(metas["description"]) > 80, "meta description too short")
        title_el = [el for el in elements if el.tag == "title"]
        expect(title_el and "Architecture Atlas" in title_el[0].all_text(), "title missing Architecture Atlas")
        canonical = [el.attrs.get("href") for el in elements if el.tag == "link" and el.attrs.get("rel") == "canonical"]
        expect(canonical == ["https://xxjackart.github.io/infra-map-public/"], "canonical link mismatch")
        icon = [el.attrs.get("href") for el in elements if el.tag == "link" and el.attrs.get("rel") == "icon"]
        expect(icon and icon[0].startswith("data:image/svg+xml"), "favicon must be inline SVG data URI")
        expect(metas.get("name") is None, "guard: description meta must use name=description")

    checker.check("metadata, canonical, OpenGraph and Twitter card contract", meta_contract)

    def assets_contract() -> None:
        scripts = [el for el in elements if el.tag == "script"]
        external_sources = [el.attrs.get("src", "") for el in scripts if "src" in el.attrs]
        expect(external_sources == ["map.js"], f"only local map.js script allowed, got {external_sources}")
        inline_scripts = [chunk for chunk in parser.script_chunks if chunk.strip()]
        inline_scripts = [chunk for chunk in inline_scripts if chunk.strip() != ""]
        expect(any("classList.replace('no-js','js')" in chunk for chunk in inline_scripts), "inline bootstrap script missing")
        allowed_inline = [chunk for chunk in inline_scripts if 'classList.replace(\'no-js\',\'js\')' in chunk]
        expect(len(allowed_inline) == len(inline_scripts), "unexpected inline script content")
        expect(re.search(r"https?://|fetch\(|XMLHttpRequest|eval\(", raw_map) is None, "map.js must not contain network calls or eval")
        icon_files = sorted(path.name for path in (DOCS / "icons").glob("*.svg"))
        expect(len(icon_files) == 8, f"expected 8 local icons, got {len(icon_files)}")
        used_icons = []
        for el in elements:
            if el.tag == "img":
                src = el.attrs.get("src", "")
                expect(src.startswith("icons/") and ".." not in src, f"img src must stay local: {src!r}")
                expect((DOCS / src).is_file(), f"missing local image: {src}")
                used_icons.append(Path(src).name)
            if el.tag == "link" and el.attrs.get("rel") == "stylesheet":
                raise AssertionError("no external stylesheet allowed")
            if el.tag in {"iframe", "object", "embed", "audio", "video", "source"}:
                raise AssertionError(f"unexpected embedded resource tag: {el.tag}")
        expect(sorted(set(used_icons)) == icon_files, f"icons used != icons shipped: {sorted(set(used_icons))} vs {icon_files}")
        expect(re.search(r"url\(\s*['\"]?https?://|@import", css) is None, "CSS must not load external resources")
        for rel, text in (("index.html", raw_html), ("map.js", raw_map), ("README.md", raw_readme), ("QA.md", raw_qa)):
            expect("\u2014" not in text, f"em dash found in {rel}")
        expect(re.search(r"(?<![\w-])zoom\s*:", css) is None, "CSS must not use zoom")
        expect("\u2014" not in raw_notices, "em dash found in THIRD_PARTY_NOTICES.md")

    checker.check("local assets only, zero external runtime dependencies, no em dash", assets_contract)

    def anchors_contract() -> None:
        id_set = {el.attrs["id"] for el in elements if "id" in el.attrs}
        internal_targets = set()
        for el in elements:
            if el.tag != "a":
                continue
            href = el.attrs.get("href", "")
            expect(href != "", "anchor with empty href")
            if href.startswith("#"):
                expect(href[1:] in id_set, f"anchor target missing: {href}")
                internal_targets.add(href[1:])
            else:
                expect(href.startswith("https://"), f"external anchor must be https: {href}")
                expect(any(href.startswith(prefix) for prefix in ALLOWED_EXTERNAL_PREFIXES), f"unexpected external link: {href}")
        for target in ("atlas", "flow", "decisions", "stack", "boundary"):
            expect(target in internal_targets, f"missing nav target #{target}")

    checker.check("anchor links resolve and external links are allow-listed", anchors_contract)

    # ---------------------------------------------------------------- nodes
    def nodes_contract() -> None:
        expect(len(node_elements) == 19, f"expected 19 capability nodes, got {len(node_elements)}")
        seen = {}
        titles = {}
        for el in node_elements:
            attrs = el.attrs
            node_id = attrs["data-node"]
            expect(node_id not in seen, f"duplicate node id {node_id}")
            seen[node_id] = attrs
            title_nodes = [child for child in el.iter() if child.tag == "strong"]
            expect(len(title_nodes) == 1, f"node {node_id} needs one <strong>")
            titles[node_id] = title_nodes[0].all_text().strip()
            small_nodes = [child for child in el.iter() if child.tag == "small"]
            expect(len(small_nodes) == 1 and small_nodes[0].all_text().strip(), f"node {node_id} needs a subtitle")
            expect(attrs.get("aria-pressed") == "false", f"node {node_id} must start unselected")
            for data_attr in ("data-description", "data-tools", "data-boundary", "data-failure"):
                minimum = 12 if data_attr == "data-tools" else 24
                expect(len(attrs.get(data_attr, "").strip()) >= minimum, f"node {node_id} {data_attr} missing or too short")
            tools = [tool for tool in attrs["data-tools"].split("|") if tool]
            expect(len(tools) >= 2, f"node {node_id} needs at least 2 tools")
            expect(attrs.get("data-position", "") != "", f"node {node_id} position missing")
            icon_imgs = [child for child in el.iter() if child.tag == "img"]
            monograms = [child for child in el.iter() if "monogram" in child.classes()]
            expect(bool(icon_imgs) ^ bool(monograms), f"node {node_id} needs exactly one icon source")
            if monograms:
                expect(monograms[0].all_text().strip() != "", f"node {node_id} monogram empty")
            expect(f"node-{attrs['data-layer']}" in el.classes(), f"node {node_id} missing layer class")
        actual = [(attrs["data-node"], attrs["data-layer"], int(attrs["data-position"]), titles[attrs["data-node"]]) for attrs in seen.values()]
        # preserve DOM order
        dom_order = [(el.attrs["data-node"], el.attrs["data-layer"], int(el.attrs["data-position"]), titles[el.attrs["data-node"]]) for el in node_elements]
        expect(dom_order == EXPECTED_NODES, f"node model mismatch: {dom_order}")
        expect(seen["models"].get("class", "").find("node-external") >= 0, "models node must carry node-external")
        expect(sum(1 for attrs in seen.values() if "node-external" in attrs.get("class", "")) == 1, "only models may be external")

    checker.check("19 capability nodes with complete metadata, icons and order", nodes_contract)

    def node_geometry_contract() -> None:
        boxes = []
        for el in node_elements:
            style = el.attrs.get("style", "")
            x = parse_px(style, "x")
            y = parse_px(style, "y")
            w = parse_px(style, "w")
            layer = el.attrs["data-layer"]
            h = 54 if layer == "trust" else 62
            expect(abs(y - BAND_CENTERS[layer]) < 0.01, f"node {el.attrs['data-node']} not on layer centre")
            top, bottom = BAND_RANGES[layer]
            expect(y - h / 2 >= top and y + h / 2 <= bottom, f"node {el.attrs['data-node']} leaves its band")
            expect(x - w / 2 >= 18 and x + w / 2 <= CANVAS_W - 18, f"node {el.attrs['data-node']} leaves canvas")
            if layer == "trust":
                expect(w == 158, f"trust node {el.attrs['data-node']} width must be 158")
            boxes.append((el.attrs["data-node"], x - w / 2, y - h / 2, x + w / 2, y + h / 2))
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                a, b = boxes[i], boxes[j]
                if a[0] == b[0]:
                    continue
                overlap_x = min(a[3], b[3]) - max(a[1], b[1])
                overlap_y = min(a[4], b[4]) - max(a[2], b[2])
                expect(not (overlap_x > 0 and overlap_y > 0), f"nodes overlap: {a[0]} and {b[0]}")

    checker.check("canvas geometry: nodes inside bands, no overlaps", node_geometry_contract)

    def layer_contract() -> None:
        labels = by_class("layer-label")
        expect(len(labels) == 5, f"expected 5 layer labels, got {len(labels)}")
        for layer, label in zip(EXPECTED_LAYERS, labels):
            expect(f"layer-{layer}" in label.classes(), f"layer label order mismatch for {layer}")
            num = int(label.attrs.get("style", "0").split("--y:")[1].split("px")[0])
            expect(abs(num - BAND_CENTERS[layer]) < 0.01, f"layer label {layer} misaligned")
        names = " ".join(label.all_text() for label in labels).upper()
        for word in ("SURFACES", "AGENCY", "INTELLIGENCE", "AUTOMATION", "TRUST PLANE"):
            expect(word in names, f"layer label text missing {word}")
        bands = [el for el in elements if el.tag == "g" and "band" in el.classes()]
        expect(len(bands) == 5, f"expected 5 SVG bands, got {len(bands)}")
        for layer in EXPECTED_LAYERS:
            expect(any(f"band-{layer}" in band.classes() for band in bands), f"missing SVG band for {layer}")
        counts = Counter(el.attrs["data-layer"] for el in node_elements)
        expect(dict(counts) == {"surfaces": 3, "agency": 3, "intelligence": 4, "automation": 3, "trust": 6}, f"layer counts mismatch: {dict(counts)}")
        for value in ("19", "05", "06", "02", "00"):
            expect(any(el.tag == "strong" and el.all_text().strip() == value for el in elements), f"posture number {value} missing")

    checker.check("five layers, labels, bands and posture ledger match node model", layer_contract)

    def edges_contract() -> None:
        expect(len(edge_elements) == 16, f"expected 16 logical edges, got {len(edge_elements)}")
        dom_edges = []
        for el in edge_elements:
            eid = el.attrs.get("data-edge")
            dom_edges.append((eid, el.attrs.get("data-from"), el.attrs.get("data-to"), el.attrs.get("data-kind")))
            expect(el.attrs.get("d", "").startswith("M"), f"edge {eid} path missing")
            expect("marker-end" in el.attrs or el.attrs.get("data-dir") == "both", f"edge {eid} missing arrow")
            expect(el.attrs.get("data-from") in {n[0] for n in EXPECTED_NODES}, f"edge {eid} unknown from")
            expect(el.attrs.get("data-to") in {n[0] for n in EXPECTED_NODES}, f"edge {eid} unknown to")
        expect(dom_edges == EXPECTED_EDGES, f"edge model mismatch: {dom_edges}")
        boundary_edges = [edge for edge in dom_edges if edge[3] == "boundary"]
        expect(boundary_edges == [("agenthub-models", "agenthub", "models", "boundary")], "boundary edge contract mismatch")
        incident = defaultdict(int)
        for _, src, dst, _ in dom_edges:
            incident[src] += 1
            incident[dst] += 1
        for node_id, layer, _, _ in EXPECTED_NODES:
            if layer != "trust":
                expect(incident[node_id] > 0, f"capability node {node_id} has no logical edge")
        rel = [el.attrs.get("data-rel") for el in elements if "data-rel" in el.attrs]
        expect(rel == [edge[0] for edge in EXPECTED_EDGES], "accessible relationship list must mirror edges")
        for el in elements:
            if "data-rel" in el.attrs:
                expect(len(el.all_text().strip()) > 12, f"relationship text too short: {el.attrs['data-rel']}")
        for marker in ("arrow-flow", "arrow-boundary"):
            expect(any(el.tag == "marker" and el.attrs.get("id") == marker for el in elements), f"marker {marker} missing")

    checker.check("16 logical edges, endpoints, accessible relationship text and markers", edges_contract)

    def modes_contract() -> None:
        views = [el for el in elements if "view-btn" in el.classes()]
        expect(len(views) == 2, "expected two atlas view buttons")
        expect([el.attrs.get("data-view") for el in views] == ["system", "trust"], "view mode order mismatch")
        expect([el.attrs.get("aria-pressed") for el in views] == ["true", "false"], "initial view mode should be system")
        expect("view-trust" in css and ".atlas-shell.view-trust" in css, "trust view CSS missing")
        expect("has-focus" in raw_map and "is-selected" in raw_map and "is-active" in raw_map, "selection state logic missing")
        expect('aria-live="polite"' in raw_html, "detail live region missing")

    checker.check("system and trust view modes with live inspector", modes_contract)

    # ------------------------------------------------------------- content
    def content_contract() -> None:
        expect(len(by_class("flow-step")) == 6, "expected 6 flow steps")
        expect(len(by_class("decision")) == 8, "expected 8 architectural decisions")
        expect(len([el for el in by_class("decision-rejected") if "Rejected alternative" in el.all_text()]) == 8, "each decision needs a rejected alternative")
        expect(len(by_class("stack-card")) == 5, "expected 5 stack cards")
        expect(len(by_class("chip")) >= 30, "stack cards need tool chips")
        boundary_cols = by_class("boundary-col")
        expect(len(boundary_cols) == 2, "expected two boundary columns")
        expect(all(len([child for child in col.iter() if child.tag == "li"]) == 5 for col in boundary_cols), "boundary lists must each have 5 items")
        boundary_text = " ".join(col.all_text() for col in boundary_cols).lower()
        for phrase in ("addresses", "domains", "hostnames", "locations", "ports", "versions", "usernames", "credentials", "volumes", "live health"):
            expect(phrase in boundary_text, f"boundary withheld list missing {phrase}")
        text_lower = body_text.lower()
        for phrase in ("architecture atlas", "private ai", "engineered", "as a system", "public boundary", "decision record", "signal to action", "responsibility index"):
            expect(phrase in text_lower, f"missing editorial section phrase: {phrase}")
        expect("em dash test" not in text_lower, "control phrase should not exist")
        expect(any(el.tag == "h1" and "Private AI" in el.all_text() for el in elements), "hero h1 missing")
        expect(len(by_class("relationship-list")) == 1, "relationship list missing")

    checker.check("editorial sections, counts and public boundary copy", content_contract)

    def assets_metrics_contract() -> None:
        png = (DOCS / "social-preview.png").read_bytes()
        expect(png[:8] == b"\x89PNG\r\n\x1a\n", "social preview is not PNG")
        width, height = struct.unpack(">II", png[16:24])
        expect((width, height) == (1200, 630), f"social preview size mismatch: {width}x{height}")
        expect(len(png) > 20000, "social preview suspiciously small")
        pkg = json.loads(raw_package)
        expect(pkg.get("version") == "7.0.0", "package version must be 7.0.0")
        expect(set(pkg.get("scripts", {})) >= {"test", "test:unit", "test:static", "test:print", "test:browser"}, "package scripts incomplete")
        expect((DOCS / ".nojekyll").is_file(), "docs/.nojekyll missing")
        expect((DOCS / "robots.txt").is_file(), "docs/robots.txt missing")
        expect("disallow" not in (DOCS / "robots.txt").read_text(encoding="utf-8").lower(), "robots.txt must not disallow")

    checker.check("social preview 1200x630, package metadata and static host files", assets_metrics_contract)

    def third_party_contract() -> None:
        expect("16.35.0" in raw_notices, "Simple Icons version must be pinned")
        expect("CC0 1.0" in raw_notices, "CC0 license missing")
        expect("simple-icons/simple-icons" in raw_notices, "upstream missing")
        for icon in sorted(path.name for path in (DOCS / "icons").glob("*.svg")):
            expect(f"`{icon}`" in raw_notices, f"THIRD_PARTY_NOTICES missing {icon}")
        expect("monogram" in raw_notices.lower(), "monogram provenance note missing")

    checker.check("third-party icon provenance and monogram note", third_party_contract)

    def readme_contract() -> None:
        expect("https://xxjackart.github.io/infra-map-public/" in raw_readme, "README live URL missing")
        expect("Architecture Atlas" in raw_readme, "README title missing")
        expect("v7.0" in raw_readme, "README version missing")
        expect("19 capabilities" in raw_readme, "README capability count missing")
        expect("python3 -m http.server 4174 --directory docs" in raw_readme, "README preview command changed")
        expect("no external runtime dependencies" in raw_readme.lower(), "README dependency claim missing")
        expect("QA.md" in raw_readme, "README QA link missing")
        expect("#map-" in raw_readme or "legacy" in raw_readme.lower(), "README legacy deep-link note missing")
        expect("19 capabilities" in raw_qa and "v7.0" in raw_qa, "QA.md missing v7 facts")
        expect("npm test" in raw_qa and ("checks passed" in raw_qa or "PASS" in raw_qa), "QA.md missing test evidence")
        expect("GitHub Pages" in raw_qa, "QA.md missing Pages section")

    checker.check("README and QA contracts describe the v7 artifact", readme_contract)

    # ------------------------------------------------------------ security
    def security_scan() -> None:
        extra_public_text = "\n".join(
            path.read_text(encoding="utf-8")
            for path in (README, QA, ROOT / "tools" / "social.html")
            if path.is_file()
        )
        visible_text = " ".join([body_text, " ".join(el.attrs.get("content", "") for el in elements if el.tag == "meta"), extra_public_text])
        # Strip allowed public URLs before scanning
        scrub = visible_text
        for prefix in ALLOWED_EXTERNAL_PREFIXES:
            scrub = scrub.replace(prefix, " ")
        scrub = scrub.replace("https://github.com/xxjackart/infra-map-public/blob/main/QA.md", " ")
        scrub = scrub.replace("16.35.0", " ")
        scrub = scrub.replace("127.0.0.1", " ").replace("localhost", " ").replace(":4174", " ")
        patterns = [
            (r"\b(?:\d{1,3}\.){3}\d{1,3}\b", "IP address"),
            (r"\bv?\d+\.\d+\.\d+\b", "software version literal"),
            (r":\d{4,5}\b", "port literal"),
            (r"(?:password|passwd|secret_key|api_key)\s*[:=]", "credential assignment"),
        ]
        for pattern, label in patterns:
            match = re.search(pattern, scrub, re.I)
            expect(match is None, f"sensitive {label} leaked in published text: {match.group(0) if match else ''!r}")
        local_blocklist = ROOT / "tests" / "local_blocklist.txt"
        checked_tokens = 0
        if local_blocklist.is_file():
            public_text_files = [
                INDEX, MAP_JS, README, QA, ROOT / "THIRD_PARTY_NOTICES.md",
                ROOT / "tools" / "social.html", PACKAGE,
                ROOT / "tests" / "map.test.js", ROOT / "tests" / "run.html",
                ROOT / "tests" / "run_static_tests.py", ROOT / "tests" / "run_print_tests.py",
                ROOT / "tests" / "run_browser_tests.py",
            ]
            haystack = "\n".join(
                path.read_text(encoding="utf-8") for path in public_text_files if path.is_file()
            )
            for line in local_blocklist.read_text(encoding="utf-8").splitlines():
                token = line.strip()
                if not token or token.startswith("#"):
                    continue
                checked_tokens += 1
                expect(token.lower() not in haystack.lower(), f"local blocklist token found in public files: {token!r}")
        print(f"[INFO] local blocklist tokens checked: {checked_tokens}")
        # Published docs must not leak versions or host references through data attributes either
        for el in node_elements:
            for attr in ("data-description", "data-boundary", "data-failure", "data-tools"):
                value = el.attrs.get(attr, "")
                expect("http" not in value and "/" not in value, f"node {el.attrs['data-node']} {attr} contains URL/path-like content")

    checker.check("sensitive literal and local blocklist scan", security_scan)

    def css_print_and_a11y_contract() -> None:
        expect("@page { size: A4 landscape; margin: 10mm; }" in css, "@page contract missing")
        print_block = braced_block(css, "@media print")
        canvas = re.search(r"\.atlas-canvas\s*\{([^}]*)\}", print_block)
        expect(canvas is not None, "print .atlas-canvas block missing")
        expect(re.search(r"transform:\s*scale\(\.58\)", canvas.group(1)) is not None, "print canvas must scale(.58)")
        expect("transform-origin: top left" in canvas.group(1), "print transform-origin missing")
        expect("zoom" not in print_block, "print block must not contain zoom")
        viewport = re.search(r"\.atlas-viewport\s*\{([^}]*)\}", print_block)
        expect(viewport is not None and "overflow: hidden" in viewport.group(1) and "height: 432px" in viewport.group(1), "print viewport contract mismatch")
        expect(re.search(r"\.node\s*\{[^}]*opacity:\s*1\s*!important", print_block) is not None, "print nodes must be fully opaque")
        expect(".node-copy small { color: #333 !important; }" in print_block, "print subtitle rule missing")
        expect("prefers-reduced-motion: reduce" in css, "reduced motion media query missing")
        expect("animation: none !important" in css, "reduced motion must stop animations")
        expect(":focus-visible" in css, "focus-visible styles missing")
        expect(".skip {" in css and ".sr-only {" in css, "accessibility utilities missing")
        expect('class="atlas-viewport" id="atlas-viewport" tabindex="0" role="region"' in raw_html, "atlas viewport landmark/tabindex missing")
        expect(re.search(r'@media \(max-width: 640px\)', css) is not None, "mobile breakpoint missing")

    checker.check("print contract, reduced motion, focus and mobile CSS", css_print_and_a11y_contract)

    print(f"\nstatic checks: {checker.passed} passed, {len(checker.failures)} failed")
    if checker.failures:
        for name, detail in checker.failures:
            print(f"  FAILED {name}: {detail}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
