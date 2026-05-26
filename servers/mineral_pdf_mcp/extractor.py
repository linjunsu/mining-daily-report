"""PDF resource extractors for mineral-pdf-mcp."""
from __future__ import annotations

import io
import os
import re
from typing import Any, Optional

import httpx
import pdfplumber

from .schemas import ExtractResult, ResourceItem


class MockResourceExtractor:
    """Mock extractor returning realistic Pilgangoora resource data."""

    MOCK_RESOURCES: list[dict[str, Any]] = [
        {
            "project": "Pilgangoora", "category": "Measured",
            "ore_tonnage": 89.2, "ore_tonnage_unit": "Mt",
            "grade": 1.21, "grade_unit": "% Li2O",
            "contained": 1.08, "contained_unit": "Mt Li2O",
            "page": 42, "confidence": 0.72,
            "source_text": "[MOCK] Measured Resources: 89.2 Mt at 1.21% Li2O for 1.08 Mt contained Li2O",
        },
        {
            "project": "Pilgangoora", "category": "Indicated",
            "ore_tonnage": 123.4, "ore_tonnage_unit": "Mt",
            "grade": 1.12, "grade_unit": "% Li2O",
            "contained": 1.38, "contained_unit": "Mt Li2O",
            "page": 42, "confidence": 0.78,
            "source_text": "[MOCK] Indicated Resources: 123.4 Mt at 1.12% Li2O for 1.38 Mt contained Li2O",
        },
        {
            "project": "Pilgangoora", "category": "Inferred",
            "ore_tonnage": 56.7, "ore_tonnage_unit": "Mt",
            "grade": 0.98, "grade_unit": "% Li2O",
            "contained": 0.56, "contained_unit": "Mt Li2O",
            "page": 42, "confidence": 0.72,
            "source_text": "[MOCK] Inferred Resources: 56.7 Mt at 0.98% Li2O for 0.56 Mt contained Li2O",
        },
        {
            "project": "Pilgangoora", "category": "Proven",
            "ore_tonnage": 45.3, "ore_tonnage_unit": "Mt",
            "grade": 1.18, "grade_unit": "% Li2O",
            "contained": 0.53, "contained_unit": "Mt Li2O",
            "page": 45, "confidence": 0.68,
            "source_text": "[MOCK] Proven Reserves: 45.3 Mt at 1.18% Li2O for 0.53 Mt contained Li2O",
        },
        {
            "project": "Pilgangoora", "category": "Probable",
            "ore_tonnage": 62.1, "ore_tonnage_unit": "Mt",
            "grade": 1.08, "grade_unit": "% Li2O",
            "contained": 0.67, "contained_unit": "Mt Li2O",
            "page": 45, "confidence": 0.68,
            "source_text": "[MOCK] Probable Reserves: 62.1 Mt at 1.08% Li2O for 0.67 Mt contained Li2O",
        },
    ]

    async def extract(self, pdf_url: str) -> ExtractResult:
        items = [ResourceItem(**r) for r in self.MOCK_RESOURCES]
        return ExtractResult(
            resources=items,
            warnings=["[MOCK] 当前使用模拟 PDF 资源量数据。配置真实 PDF URL 以获取实际数据。"],
            detected_standard="NI 43-101",
            document_title="Pilgangoora Mineral Resource and Ore Reserve Estimate",
        )


class ResourceExtractor:
    """Real PDF resource extractor using pdfplumber for text and table parsing.

    Downloads a PDF via HTTP, extracts text from every page, and parses
    mineral resource / ore reserve summary tables following JORC and
    NI 43-101 reporting conventions.

    Supported categories (auto-detected from text):
        Resources — Measured, Indicated, Inferred
        Reserves  — Proven, Probable

    For each row the parser expects at least two numeric columns after the
    category label:
        Category   Tonnage (Mt)   Grade (% / g/t)   [further columns …]

    Contained metal is calculated as  tonnage × grade / 100  by default.
    """

    # Categories searched for in text
    _RESOURCE_CATEGORIES = ("Measured", "Indicated", "Inferred")
    _RESERVE_CATEGORIES = ("Proven", "Proved", "Probable")
    _ALL_CATEGORIES = (*_RESOURCE_CATEGORIES, *_RESERVE_CATEGORIES, "Total")

    # Confidence values tied to JORC / NI 43-101 classification rigour
    _CONFIDENCE: dict[str, float] = {
        "Measured": 0.90,
        "Indicated": 0.75,
        "Inferred": 0.50,
        "Proven": 0.85,
        "Proved": 0.85,
        "Probable": 0.65,
        "Total": 0.70,
    }

    _BLOCK_SIZE = 5  # lines of preamble to search for section context

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------

    async def extract(self, pdf_url: str) -> ExtractResult:
        """Download *pdf_url* and return structured resource/reserve data."""
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                resp = await client.get(
                    pdf_url,
                    headers={"User-Agent": "MiningDailyReport/0.2"},
                    follow_redirects=True,
                )
                resp.raise_for_status()

            content_type = resp.headers.get("content-type", "").lower()
            if "pdf" not in content_type and not pdf_url.lower().endswith(".pdf"):
                return ExtractResult(
                    resources=[],
                    warnings=[f"URL 不是 PDF 文件（Content-Type: {content_type}）"],
                )

            return self._parse_pdf(resp.content, pdf_url)

        except httpx.HTTPError as e:
            return ExtractResult(resources=[], warnings=[f"PDF 下载失败: {e}"])
        except Exception as e:
            return ExtractResult(resources=[], warnings=[f"PDF 解析异常: {e}"])

    # ------------------------------------------------------------------
    # PDF → text → ResourceItem pipeline
    # ------------------------------------------------------------------

    def _parse_pdf(self, pdf_bytes: bytes, pdf_url: str) -> ExtractResult:
        """Open the PDF, extract text page by page, and parse resource rows."""
        resources: list[ResourceItem] = []
        full_text_parts: list[str] = []
        document_title = ""

        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            if pdf.metadata:
                document_title = (pdf.metadata.get("Title") or "").strip()

            for page_num, page in enumerate(pdf.pages, 1):
                text = page.extract_text()
                if not text:
                    continue
                full_text_parts.append(f"---PAGE {page_num}---\n{text}")

                page_items = self._extract_from_page(text, page_num)
                resources.extend(page_items)

        full_text = "\n".join(full_text_parts)
        detected = self._detect_standard(full_text)
        project = self._detect_project(full_text, document_title) or self._detect_project_from_url(pdf_url)

        for r in resources:
            if not r.project:
                r.project = project

        warnings: list[str] = []
        if not resources:
            warnings.append(
                "未在PDF中识别到符合JORC/NI 43-101格式的资源量/储量表格数据。"
                "请确认PDF包含标准的矿产资源量和矿石储量汇总表。"
            )
        else:
            warnings.append(
                f"[PDF] 成功从PDF中提取 {len(resources)} 条资源量/储量记录"
                f"（项目: {project or '未知'}, 标准: {detected}）。"
            )

        return ExtractResult(
            resources=resources,
            warnings=warnings,
            detected_standard=detected,
            document_title=document_title,
        )

    # ------------------------------------------------------------------
    # Page-level extraction
    # ------------------------------------------------------------------

    def _extract_from_page(self, text: str, page_num: int) -> list[ResourceItem]:
        """Return every recognised resource/reserve row on a single page."""
        resources: list[ResourceItem] = []
        lines = text.split("\n")

        # Pre-compute page-level commodity hints for unit inference
        page_has_lithium = bool(re.search(
            r'\bLi2O\b|\bLi₂O\b|\bLithium\b|\bSpodumene\b', text, re.IGNORECASE,
        ))

        for i, line in enumerate(lines):
            line = line.strip()
            if not line:
                continue

            # Determine section context from the preceding few lines
            context_start = max(0, i - self._BLOCK_SIZE)
            context = " ".join(lines[context_start:i])
            section = self._detect_section(line) or self._detect_section(context)

            item = self._parse_row(line, page_num, section, page_has_lithium)
            if item:
                resources.append(item)

        return resources

    # ------------------------------------------------------------------
    # Row parser
    # ------------------------------------------------------------------

    _CAT_RE = re.compile(
        rf'\b({"|".join(_ALL_CATEGORIES)})\b',
        re.IGNORECASE,
    )

    # Token that looks like a table cell number (possibly with unit suffix)
    _NUMERIC_TOKEN = re.compile(r'^[\d,]+\.?\d*\s*[%kKmMbBtTgGpP]?$')

    def _parse_row(
        self, line: str, page_num: int, section: str,
        page_has_lithium: bool = False,
    ) -> Optional[ResourceItem]:
        """Try to parse *line* as a table row like ``Measured  22.1  1.34 …``.

        Parameters
        ----------
        line:
            A single line of text (already stripped).
        page_num:
            1-based page number for provenance.
        section:
            ``"resource"``, ``"reserve"``, or ``""`` (unknown).
        page_has_lithium:
            Whether the full page mentions lithium/Li2O — passed
            through to unit inference for context-aware detection.
        """
        # --- locate the category keyword -----------------------------------
        m_cat = self._CAT_RE.search(line)
        if not m_cat:
            return None
        category = m_cat.group(1).capitalize()
        remainder = line[m_cat.end():].strip()

        # --- guard: remainder must start with numeric tokens ----------------
        # Real table rows: "22.1 1.34 146 0.44 …"
        # False positives:  "capital expenditure of $1.2B" or "Ore Reserves are 9%"
        tokens = remainder.split()
        numeric_count = 0
        for token in tokens:
            if self._NUMERIC_TOKEN.match(token):
                numeric_count += 1
            else:
                break  # first non-numeric token stops us

        if numeric_count < 2:
            return None

        # --- extract at least two numbers -----------------------------------
        numbers = [t.rstrip("%kKmMbBtTgGpP") for t in tokens[:numeric_count]]
        numbers = [n.replace(",", "") for n in numbers]

        try:
            tonnage = float(numbers[0])
            grade = float(numbers[1])
        except ValueError:
            return None

        # Basic sanity checks
        if not (0 < tonnage <= 100_000):
            return None
        if not (0 < grade <= 100):
            # grade could be ppm for precious metals, allow wider range
            if not (0 < grade <= 100_000):
                return None

        # --- unit detection (uses broader page context this line sits in) ---
        tonnage_unit, grade_unit, contained_unit = self._infer_units(line, page_has_lithium)

        # --- contained metal ------------------------------------------------
        if grade_unit.startswith("%"):
            contained = round(tonnage * grade / 100, 2)
        else:
            # g/t style: keep grade as-is, contained is approximate
            contained = round(tonnage * grade / 1000, 2)

        confidence = self._CONFIDENCE.get(category, 0.6)
        project = self._detect_project(line, "")

        return ResourceItem(
            project=project,
            category=category,
            ore_tonnage=tonnage,
            ore_tonnage_unit=tonnage_unit,
            grade=grade,
            grade_unit=grade_unit,
            contained=contained,
            contained_unit=contained_unit,
            page=page_num,
            confidence=confidence,
            source_text=line[:200],
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _infer_units(line: str, page_has_lithium: bool = False) -> tuple[str, str, str]:
        """Guess units from textual clues in *line* and broader page context.

        Uses word-boundary matching for chemical symbols to avoid
        false matches (e.g. ``inferred`` contains ``fe``).
        """
        line_lower = line.lower()

        # Tonnage unit
        if re.search(r'\bkt\b', line_lower):
            tonnage_unit = "kt"
        elif re.search(r'\bbt\b', line_lower):
            tonnage_unit = "Bt"
        else:
            tonnage_unit = "Mt"

        # Grade unit — word-boundary patterns for element/compound symbols
        if "g/t" in line_lower:
            grade_unit = "g/t"
        elif re.search(r'\bLi2O\b|\bLi₂O\b|\bLithium\b|\bSpodumene\b', line, re.IGNORECASE):
            grade_unit = "% Li2O"
        elif re.search(r'\bCu\b|\bCopper\b', line, re.IGNORECASE):
            grade_unit = "% Cu"
        elif re.search(r'\bFe\b|\bIron\b|\bFe2O3\b', line, re.IGNORECASE):
            grade_unit = "% Fe"
        elif re.search(r'\bNi\b|\bNickel\b', line, re.IGNORECASE):
            grade_unit = "% Ni"
        elif re.search(r'\bTa2O5\b|\bTa₂O₅\b|\bTantalum\b', line, re.IGNORECASE):
            grade_unit = "ppm Ta2O5"
        elif re.search(r'\bAu\b|\bGold\b', line, re.IGNORECASE):
            grade_unit = "g/t Au"
        else:
            # No commodity detected in the line — use page-level hints
            if page_has_lithium:
                grade_unit = "% Li2O"
            else:
                grade_unit = "%"

        # Contained unit
        if grade_unit.startswith("%"):
            commodity = grade_unit.removeprefix("% ")
            contained_unit = f"{tonnage_unit} {commodity}"
        elif grade_unit == "g/t Au":
            contained_unit = f"Moz Au"
        else:
            contained_unit = f"{tonnage_unit}"

        return tonnage_unit, grade_unit, contained_unit

    @staticmethod
    def _detect_section(text: str) -> str:
        """Return ``"resource"``, ``"reserve"``, or ``""``."""
        if re.search(r'Mineral\s+Resource', text, re.IGNORECASE):
            return "resource"
        if re.search(r'Ore\s+Reserve', text, re.IGNORECASE):
            return "reserve"
        return ""

    @staticmethod
    def _detect_standard(text: str) -> str:
        """Identify the reporting standard from document body text."""
        if re.search(r'JORC|Australasian\s+Code', text, re.IGNORECASE):
            return "JORC"
        if re.search(r'NI\s*43-101|CIM\s+Definition', text, re.IGNORECASE):
            return "NI 43-101"
        if re.search(r'SEC\s+SK-1300|S-K\s*1300', text, re.IGNORECASE):
            return "SEC SK-1300"
        if re.search(r'Mineral\s+Resource', text, re.IGNORECASE):
            return "JORC/NI 43-101"
        return "unknown"

    @staticmethod
    def _detect_project(text: str, title: str) -> str:
        """Heuristically extract the project/deposit name."""
        # Document title is the best signal
        search_in = f"{title}\n{text[:3000]}"

        # Explicit "Project:" or "Operation:" prefix
        m = re.search(
            r'(?:Project|Operation|Mine|Deposit)\s*[：:]\s*([\w\s\-]+)',
            search_in, re.IGNORECASE,
        )
        if m:
            name = m.group(1).strip()
            if 3 <= len(name) <= 60:
                return name

        # Well-known lithium projects
        well_known = [
            "Pilgangoora", "Pilbara", "Greenbushes", "Wodgina",
            "Mt Holland", "Mount Holland", "Kathleen Valley",
            "Mt Marion", "Mount Marion", "Bald Hill",
            "Finniss", "Rosebery", "Earl Grey",
        ]
        for name in well_known:
            if re.search(re.escape(name), search_in, re.IGNORECASE):
                return name

        # Fallback: first 2-4 words of title before a dash/delimiter
        if title:
            m = re.match(r'^([\w\s.]+?)(?:\s*[-–—:]\s*|\s+(?:Limited|Ltd|ASX|Announcement))', title)
            if m:
                candidate = m.group(1).strip()
                if 3 <= len(candidate) <= 50:
                    return candidate

        return ""

    @staticmethod
    def _detect_project_from_url(url: str) -> str:
        """Guess project from filename in URL."""
        m = re.search(r'/([^/]+)\.pdf', url, re.IGNORECASE)
        if m:
            return m.group(1)[:60]
        return ""
