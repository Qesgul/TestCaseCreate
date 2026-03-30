#!/usr/bin/env python3
"""
测试用例导出模块：负责将 Markdown 用例和报告导出为 Excel/CSV/Word。
"""
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List

from case_quality_service import CaseQualityService

try:
    import pandas as pd
    PANDAS_AVAILABLE = True
except ImportError:
    PANDAS_AVAILABLE = False

try:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    DOCX_AVAILABLE = True
except ImportError:
    DOCX_AVAILABLE = False


class TestCaseExporter:
    """已评审版本的格式导出工具 - 将Markdown转换为Excel/Word"""

    def __init__(self, source_dir: Path, target_dir: Path = None):
        self.source_dir = source_dir
        self.target_dir = target_dir if target_dir is not None else source_dir / "已评审"
        self.target_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def parse_test_cases_from_markdown(md_content: str) -> List[Dict[str, str]]:
        """委托给 CaseQualityService 的统一解析实现"""
        return CaseQualityService.parse_test_cases_from_markdown(md_content)

    @staticmethod
    def _parse_test_cases_from_markdown(md_content: str) -> List[Dict[str, str]]:
        """兼容旧调用"""
        return CaseQualityService.parse_test_cases_from_markdown(md_content)

    def export_test_cases_to_excel(self, test_cases: List[Dict[str, str]], filename: str = "test_cases.xlsx"):
        if not PANDAS_AVAILABLE:
            print("⚠️  警告：请安装 pandas 和 openpyxl 以支持 Excel 导出")
            return False
        try:
            df = pd.DataFrame([c.copy() for c in test_cases])
            output_path = self.target_dir / filename
            from openpyxl import load_workbook
            from openpyxl.styles import Alignment
            from openpyxl.utils import get_column_letter

            df.to_excel(output_path, index=False, engine="openpyxl")
            wb = load_workbook(output_path)
            ws = wb.active
            header_cells = list(ws[1])
            headers = [c.value for c in header_cells]

            def col_index_for(header_name: str):
                try:
                    return headers.index(header_name) + 1
                except ValueError:
                    return None

            step_idx = col_index_for("测试步骤")
            expected_idx = col_index_for("预期结果")
            wrap_top = Alignment(wrap_text=True, vertical="top")
            if step_idx:
                ws.column_dimensions[get_column_letter(step_idx)].width = 50
            if expected_idx:
                ws.column_dimensions[get_column_letter(expected_idx)].width = 50

            for row_idx in range(2, ws.max_row + 1):
                for idx in (step_idx, expected_idx):
                    if not idx:
                        continue
                    cell = ws.cell(row=row_idx, column=idx)
                    if cell.value is None or str(cell.value).strip() == "":
                        continue
                    val = cell.value
                    if isinstance(val, str):
                        norm = val.replace("\r\n", "\n").replace("\r", "\n")
                        if norm != val:
                            cell.value = norm
                    cell.alignment = wrap_top

            wb.save(output_path)
            print(f"✅ Excel文件已保存: {output_path}")
            return True
        except Exception as e:
            print(f"⚠️  Excel导出失败: {e}")
            import traceback
            traceback.print_exc()
            return False

    def export_test_cases_to_csv(self, test_cases: List[Dict[str, str]], filename: str = "test_cases.csv"):
        if not PANDAS_AVAILABLE:
            print("⚠️  警告：请安装 pandas 以支持 CSV 导出")
            return False
        try:
            df = pd.DataFrame(test_cases)
            output_path = self.target_dir / filename
            df.to_csv(output_path, index=False, encoding="utf-8-sig")
            print(f"✅ CSV文件已保存: {output_path}")
            return True
        except Exception as e:
            print(f"⚠️  CSV导出失败: {e}")
            return False

    def export_test_report_to_docx(self, report_content: str, filename: str = "测试报告.docx"):
        if not DOCX_AVAILABLE:
            print("⚠️  警告：请安装 python-docx 以支持 Word 导出")
            return False
        try:
            doc = Document()
            title = doc.add_heading("测试报告", 0)
            title.alignment = WD_ALIGN_PARAGRAPH.CENTER
            lines = report_content.split("\n")
            i = 0
            while i < len(lines):
                line = lines[i].strip()
                i += 1
                if not line:
                    continue
                if line.startswith("# "):
                    doc.add_heading(line[2:], level=1)
                elif line.startswith("## "):
                    doc.add_heading(line[3:], level=2)
                elif line.startswith("### "):
                    doc.add_heading(line[4:], level=3)
                elif line.startswith("#### "):
                    doc.add_heading(line[5:], level=4)
                elif line.startswith("|"):
                    table_lines = [line]
                    while i < len(lines) and lines[i].strip() and (lines[i].startswith("|") or lines[i].startswith("---")):
                        next_line = lines[i].strip()
                        i += 1
                        if next_line:
                            table_lines.append(next_line)
                    if len(table_lines) >= 3:
                        headers = [cell.strip() for cell in table_lines[0].split("|")[1:-1]]
                        data_lines = table_lines[2:] if len(table_lines) > 1 and table_lines[1].startswith("|") else table_lines[1:]
                        table = doc.add_table(rows=1, cols=len(headers))
                        table.style = "Table Grid"
                        for j, header in enumerate(headers):
                            table.rows[0].cells[j].text = header
                        for data_line in data_lines:
                            if data_line.strip() and data_line.startswith("|"):
                                cells = [cell.strip() for cell in data_line.split("|")[1:-1]]
                                if len(cells) == len(headers):
                                    row_cells = table.add_row().cells
                                    for j, cell in enumerate(cells):
                                        row_cells[j].text = cell
                elif line.startswith("- ") or line.startswith("* "):
                    doc.add_paragraph(line[2:], style="ListBullet")
                elif line.startswith("1. "):
                    doc.add_paragraph(line[3:], style="ListNumber")
                else:
                    doc.add_paragraph(line)
            output_path = self.target_dir / filename
            doc.save(output_path)
            print(f"✅ Word文档已保存: {output_path}")
            return True
        except Exception as e:
            print(f"⚠️  Word文档导出失败: {e}")
            return False

    def export_all(self, product_name: str):
        print("=" * 60)
        print("开始导出已评审的测试用例和报告")
        print("=" * 60)
        test_cases_file = self.source_dir / "03_test_cases.md"
        test_report_file = self.source_dir / "05_test_report.md"
        if not test_cases_file.exists() or not test_report_file.exists():
            print("❌ 源文件不存在，请检查路径")
            return False
        test_cases_content = test_cases_file.read_text(encoding="utf-8")
        test_report_content = test_report_file.read_text(encoding="utf-8")

        print("\n📋 复制最终文件...")
        import shutil
        for filename in ["03_test_cases.md", "05_test_report.md"]:
            src_file = self.source_dir / filename
            if src_file.exists():
                shutil.copy2(src_file, self.target_dir / filename)
                print(f"  - 已复制: {filename}")

        print("\n📄 解析并导出测试用例...")
        test_cases = self._parse_test_cases_from_markdown(test_cases_content)
        safe_name = re.sub(r'[\\/*?:"<>|]', "_", product_name)
        self.export_test_cases_to_excel(test_cases, f"{safe_name}_测试用例_已评审.xlsx")
        self.export_test_cases_to_csv(test_cases, f"{safe_name}_测试用例_已评审.csv")

        print("\n📄 导出测试报告...")
        self.export_test_report_to_docx(test_report_content, f"{safe_name}_测试报告_已评审.docx")

        metadata = {
            "product_name": product_name,
            "timestamp": datetime.now().strftime("%Y%m%d"),
            "version": "V2.0",
            "status": "已评审优化",
            "source_dir": str(self.source_dir),
            "output_dir": str(self.target_dir),
        }
        (self.target_dir / "metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
        print("\n" + "=" * 60)
        print("✅ 导出完成！")
        print("=" * 60)
        return True
