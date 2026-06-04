from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from pivot_parser_worker.parsers import parse_file


class ParserTests(unittest.TestCase):
    def test_parse_markdown_sections(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            path = Path(tmp_dir) / "policy.md"
            path.write_text("# Safety\nWear badge.\n\n## Quiz\nAnswer all.", encoding="utf-8")

            result = parse_file(path)

        self.assertEqual(result.status, "succeeded")
        self.assertEqual(result.parser_type, "markdown")
        self.assertIn("Wear badge", result.text)
        self.assertEqual(result.blocks[0].section_path, "Safety")
        self.assertEqual(result.blocks[1].section_path, "Safety / Quiz")

    def test_parse_html_strips_script(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            path = Path(tmp_dir) / "page.html"
            path.write_text(
                "<h1>Intro</h1><script>hidden()</script><p>Visible text</p>",
                encoding="utf-8",
            )

            result = parse_file(path)

        self.assertEqual(result.status, "succeeded")
        self.assertIn("Visible text", result.text)
        self.assertNotIn("hidden", result.text)

    def test_parse_csv_rows(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            path = Path(tmp_dir) / "people.csv"
            path.write_text("name,role\nAlice,trainer\n", encoding="utf-8")

            result = parse_file(path)

        self.assertEqual(result.status, "succeeded")
        self.assertEqual(result.metadata["row_count"], 2)
        self.assertEqual(result.blocks[1].text, "Alice | trainer")

    def test_parse_xlsx_shared_strings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            path = Path(tmp_dir) / "sheet.xlsx"
            write_minimal_xlsx(path)

            result = parse_file(path)

        self.assertEqual(result.status, "succeeded")
        self.assertEqual(result.parser_type, "xlsx")
        self.assertIn("Name | Role", result.text)
        self.assertIn("Alice | Trainer", result.text)

    def test_image_returns_ocr_placeholder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            path = Path(tmp_dir) / "scan.png"
            path.write_bytes(b"not a real image")

            result = parse_file(path)

        self.assertEqual(result.status, "unsupported")
        self.assertEqual(result.parser_type, "image-ocr-placeholder")


def write_minimal_xlsx(path: Path) -> None:
    with zipfile.ZipFile(path, "w") as workbook:
        workbook.writestr(
            "xl/sharedStrings.xml",
            """<?xml version="1.0" encoding="UTF-8"?>
<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <si><t>Name</t></si>
  <si><t>Role</t></si>
  <si><t>Alice</t></si>
  <si><t>Trainer</t></si>
</sst>""",
        )
        workbook.writestr(
            "xl/worksheets/sheet1.xml",
            """<?xml version="1.0" encoding="UTF-8"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <sheetData>
    <row r="1"><c t="s"><v>0</v></c><c t="s"><v>1</v></c></row>
    <row r="2"><c t="s"><v>2</v></c><c t="s"><v>3</v></c></row>
  </sheetData>
</worksheet>""",
        )


if __name__ == "__main__":
    unittest.main()
