from __future__ import annotations

import csv
import html.parser
import mimetypes
import re
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from xml.etree import ElementTree

from .schemas import ParseRequest, ParseResult, TextBlock

TEXT_MIME_TYPES = {
    "text/plain",
    "text/markdown",
    "text/x-markdown",
    "application/markdown",
}

MARKDOWN_EXTENSIONS = {".md", ".markdown", ".mdown"}
IMAGE_MIME_PREFIX = "image/"
OFFICE_EXTENSIONS = {".doc", ".docx", ".ppt", ".pptx", ".xls"}
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PDF_MIME = "application/pdf"
LIBREOFFICE_BINARY_CANDIDATES = (
    "/Applications/LibreOffice.app/Contents/MacOS/soffice",
    "/opt/homebrew/bin/soffice",
    "/usr/local/bin/soffice",
)


class ParserError(RuntimeError):
    pass


class UnsupportedDocumentError(ParserError):
    pass


class HtmlTextExtractor(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style"}:
            self._skip_depth += 1
        if tag in {"p", "div", "section", "article", "br", "li", "tr", "h1", "h2", "h3"}:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"} and self._skip_depth > 0:
            self._skip_depth -= 1
        if tag in {"p", "div", "section", "article", "li", "tr", "h1", "h2", "h3"}:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            self._parts.append(data)

    def text(self) -> str:
        return normalize_text(" ".join(self._parts))


def parse_request(request: ParseRequest) -> ParseResult:
    path = path_from_uri(request.source_uri)
    mime_type = request.mime_type or infer_mime_type(path)
    result = parse_file(path, mime_type)
    return result.model_copy(
        update={
            "job_id": request.job_id,
            "tenant_id": request.tenant_id,
            "document_id": request.document_id,
        }
    )


def parse_file(path: Path, mime_type: str | None = None) -> ParseResult:
    if not path.exists():
        raise ParserError(f"source file does not exist: {path}")
    if not path.is_file():
        raise ParserError(f"source is not a file: {path}")

    mime_type = mime_type or infer_mime_type(path)
    extension = path.suffix.lower()

    if mime_type in TEXT_MIME_TYPES or extension in MARKDOWN_EXTENSIONS:
        if extension in MARKDOWN_EXTENSIONS or mime_type in {"text/markdown", "text/x-markdown", "application/markdown"}:
            return parse_markdown(path, mime_type)
        return parse_text(path, mime_type)
    if mime_type == "text/html" or extension in {".html", ".htm"}:
        return parse_html(path, mime_type)
    if mime_type == "text/csv" or extension == ".csv":
        return parse_csv(path, mime_type)
    if mime_type == XLSX_MIME or extension == ".xlsx":
        return parse_xlsx(path, mime_type)
    if mime_type == PDF_MIME or extension == ".pdf":
        return parse_pdf(path, mime_type)
    if extension in OFFICE_EXTENSIONS:
        return parse_office_via_pdf(path, mime_type)
    if mime_type and mime_type.startswith(IMAGE_MIME_PREFIX):
        return unsupported_result(
            path,
            mime_type,
            "image-ocr-placeholder",
            "image OCR is reserved for a later M1 parser integration",
        )

    return unsupported_result(
        path,
        mime_type,
        "unsupported",
        f"unsupported document type: {mime_type or extension or 'unknown'}",
    )


def parse_text(path: Path, mime_type: str | None) -> ParseResult:
    text = path.read_text(encoding="utf-8")
    normalized = normalize_text(text)
    blocks = paragraph_blocks(normalized)
    return succeeded_result(path, mime_type, "txt", normalized, blocks)


def parse_markdown(path: Path, mime_type: str | None) -> ParseResult:
    text = path.read_text(encoding="utf-8")
    blocks: list[TextBlock] = []
    section_path: list[str] = []
    buffer: list[str] = []

    def flush() -> None:
        if not buffer:
            return
        content = normalize_text("\n".join(buffer))
        if content:
            blocks.append(
                TextBlock(
                    index=len(blocks),
                    text=content,
                    section_path=" / ".join(section_path) if section_path else None,
                )
            )
        buffer.clear()

    for line in text.splitlines():
        match = re.match(r"^(#{1,6})\s+(.+)$", line)
        if match:
            flush()
            level = len(match.group(1))
            title = match.group(2).strip()
            section_path = section_path[: level - 1]
            section_path.append(title)
            buffer.append(title)
        else:
            buffer.append(line)

    flush()
    normalized = normalize_text(text)
    return succeeded_result(path, mime_type, "markdown", normalized, blocks or paragraph_blocks(normalized))


def parse_html(path: Path, mime_type: str | None) -> ParseResult:
    extractor = HtmlTextExtractor()
    extractor.feed(path.read_text(encoding="utf-8"))
    text = extractor.text()
    return succeeded_result(path, mime_type, "html", text, paragraph_blocks(text))


def parse_csv(path: Path, mime_type: str | None) -> ParseResult:
    rows: list[str] = []
    with path.open("r", encoding="utf-8", newline="") as file:
        reader = csv.reader(file)
        for row in reader:
            rows.append(" | ".join(cell.strip() for cell in row))

    blocks = [
        TextBlock(index=index, text=row, metadata={"row_number": index + 1})
        for index, row in enumerate(rows)
        if row
    ]
    text = "\n".join(row for row in rows if row)
    return succeeded_result(
        path,
        mime_type,
        "csv",
        text,
        blocks,
        metadata={"row_count": len(blocks)},
    )


def parse_xlsx(path: Path, mime_type: str | None) -> ParseResult:
    shared_strings: list[str] = []
    blocks: list[TextBlock] = []

    with zipfile.ZipFile(path) as workbook:
        if "xl/sharedStrings.xml" in workbook.namelist():
            shared_strings = read_shared_strings(workbook.read("xl/sharedStrings.xml"))

        sheet_paths = sorted(
            name
            for name in workbook.namelist()
            if name.startswith("xl/worksheets/sheet") and name.endswith(".xml")
        )
        for sheet_index, sheet_path in enumerate(sheet_paths, start=1):
            rows = read_sheet_rows(workbook.read(sheet_path), shared_strings)
            for row_index, row in enumerate(rows, start=1):
                text = " | ".join(value for value in row if value)
                if text:
                    blocks.append(
                        TextBlock(
                            index=len(blocks),
                            text=text,
                            section_path=f"sheet:{sheet_index}",
                            metadata={"sheet_index": sheet_index, "row_number": row_index},
                        )
                    )

    text = "\n".join(block.text for block in blocks)
    return succeeded_result(
        path,
        mime_type,
        "xlsx",
        text,
        blocks,
        metadata={"row_count": len(blocks)},
    )


def parse_pdf(path: Path, mime_type: str | None) -> ParseResult:
    try:
        import pdfplumber  # type: ignore[import-not-found]
    except ImportError as error:
        raise UnsupportedDocumentError(
            "PDF parsing requires pdfplumber; install parser-worker dependencies"
        ) from error

    blocks: list[TextBlock] = []
    page_count = 0
    with pdfplumber.open(path) as pdf:
        page_count = len(pdf.pages)
        for page_no, page in enumerate(pdf.pages, start=1):
            text = normalize_text(page.extract_text() or "")
            if text:
                blocks.append(
                    TextBlock(
                        index=len(blocks),
                        text=text,
                        page_no=page_no,
                        metadata={"page_width": page.width, "page_height": page.height},
                    )
                )

    combined = "\n\n".join(block.text for block in blocks)
    return succeeded_result(
        path,
        mime_type,
        "pdfplumber",
        combined,
        blocks,
        metadata={"page_count": page_count},
        warnings=[] if blocks else ["PDF parsed but no extractable text was found"],
    )


def parse_office_via_pdf(path: Path, mime_type: str | None) -> ParseResult:
    converter = LibreOfficeConverter()
    with tempfile.TemporaryDirectory(prefix="pivot-parser-") as output_dir:
        pdf_path = converter.convert_to_pdf(path, Path(output_dir))
        result = parse_pdf(pdf_path, PDF_MIME)
    return result.model_copy(
        update={
            "source_uri": str(path),
            "mime_type": mime_type,
            "parser_type": "libreoffice-pdfplumber",
            "metadata": {**result.metadata, "converted_from": path.suffix.lower()},
        }
    )


class LibreOfficeConverter:
    def __init__(self) -> None:
        self.binary = (
            shutil.which("soffice")
            or shutil.which("libreoffice")
            or first_existing_path(LIBREOFFICE_BINARY_CANDIDATES)
        )
        if self.binary is None:
            raise UnsupportedDocumentError("LibreOffice executable was not found")

    def convert_to_pdf(self, source: Path, output_dir: Path) -> Path:
        command = [
            self.binary,
            "--headless",
            "--convert-to",
            "pdf",
            "--outdir",
            str(output_dir),
            str(source),
        ]
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if completed.returncode != 0:
            detail = completed.stderr.strip() or completed.stdout.strip()
            raise ParserError(f"LibreOffice conversion failed: {detail}")

        pdf_path = output_dir / f"{source.stem}.pdf"
        if not pdf_path.exists():
            raise ParserError("LibreOffice conversion did not produce a PDF")
        return pdf_path


def read_shared_strings(xml_bytes: bytes) -> list[str]:
    root = ElementTree.fromstring(xml_bytes)
    values: list[str] = []
    for item in root.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}si"):
        parts = [
            node.text or ""
            for node in item.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t")
        ]
        values.append("".join(parts))
    return values


def read_sheet_rows(xml_bytes: bytes, shared_strings: list[str]) -> list[list[str]]:
    root = ElementTree.fromstring(xml_bytes)
    namespace = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    rows: list[list[str]] = []
    for row in root.iter(f"{namespace}row"):
        values: list[str] = []
        for cell in row.iter(f"{namespace}c"):
            cell_type = cell.attrib.get("t")
            value_node = cell.find(f"{namespace}v")
            inline_node = cell.find(f"{namespace}is/{namespace}t")
            value = ""
            if inline_node is not None and inline_node.text is not None:
                value = inline_node.text
            elif value_node is not None and value_node.text is not None:
                raw = value_node.text
                if cell_type == "s":
                    value = shared_strings[int(raw)] if raw.isdigit() else raw
                else:
                    value = raw
            values.append(value)
        rows.append(values)
    return rows


def succeeded_result(
    path: Path,
    mime_type: str | None,
    parser_type: str,
    text: str,
    blocks: list[TextBlock],
    metadata: dict[str, object] | None = None,
    warnings: list[str] | None = None,
) -> ParseResult:
    return ParseResult(
        status="succeeded",
        parser_type=parser_type,
        source_uri=str(path),
        mime_type=mime_type,
        text=text,
        blocks=blocks,
        metadata=metadata or {},
        warnings=warnings or [],
    )


def unsupported_result(path: Path, mime_type: str | None, parser_type: str, reason: str) -> ParseResult:
    return ParseResult(
        status="unsupported",
        parser_type=parser_type,
        source_uri=str(path),
        mime_type=mime_type,
        warnings=[reason],
        error_message=reason,
    )


def paragraph_blocks(text: str) -> list[TextBlock]:
    parts = [part.strip() for part in re.split(r"\n{2,}", text) if part.strip()]
    if not parts and text.strip():
        parts = [text.strip()]
    return [TextBlock(index=index, text=part) for index, part in enumerate(parts)]


def normalize_text(value: str) -> str:
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in value.splitlines()]
    compact: list[str] = []
    previous_blank = False
    for line in lines:
        blank = line == ""
        if blank and previous_blank:
            continue
        compact.append(line)
        previous_blank = blank
    return "\n".join(compact).strip()


def path_from_uri(source_uri: str) -> Path:
    if source_uri.startswith("file://"):
        return Path(source_uri.removeprefix("file://"))
    if source_uri.startswith(("http://", "https://")):
        suffix = Path(source_uri.split("?", 1)[0]).suffix
        with urllib.request.urlopen(source_uri, timeout=60) as response:
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as output:
                output.write(response.read())
                return Path(output.name)
    return Path(source_uri)


def infer_mime_type(path: Path) -> str | None:
    mime_type, _ = mimetypes.guess_type(path.name)
    if path.suffix.lower() in MARKDOWN_EXTENSIONS:
        return "text/markdown"
    return mime_type


def first_existing_path(paths: tuple[str, ...]) -> str | None:
    for path in paths:
        if Path(path).exists():
            return path
    return None
