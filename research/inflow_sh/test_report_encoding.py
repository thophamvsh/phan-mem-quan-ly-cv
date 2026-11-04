"""Prevent loss of Vietnamese in the report template during edits."""

import ast
import unittest
from pathlib import Path


class ReportEncodingTests(unittest.TestCase):
    def test_template_is_utf8_without_bom_and_preserves_vietnamese(self):
        raw = Path(__file__).with_name("report.py").read_bytes()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
        source = raw.decode("utf-8", errors="strict")
        self.assertNotIn("\ufffd", source)
        literals = "".join(
            node.value
            for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        )
        self.assertIn(
            "K\u1ebft qu\u1ea3 th\u1eed nghi\u1ec7m Qv\u1ec1 S\u00f4ng Hinh",
            literals,
        )
        self.assertIn("Th\u1ee7y v\u0103n theo d\u00f5i", literals)
