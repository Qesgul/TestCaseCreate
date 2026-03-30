#!/usr/bin/env python3
"""
测试用例生成器 - 提示词驱动的极简实现
"""
import os
import sys
import json
import re
import hashlib
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple
import argparse
from case_quality_service import CaseQualityService
from testcase_exporter import TestCaseExporter

try:
    from anthropic import Anthropic
except ImportError:
    print("请先安装依赖: pip install anthropic python-dotenv", file=sys.stderr)
    sys.exit(1)

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = lambda: None

class Config:
    """配置管理"""
    BASE_DIR = Path(__file__).parent
    INPUTS_DIR = BASE_DIR / "inputs"
    OUTPUTS_DIR = BASE_DIR / "outputs"
    PROMPTS_DIR = BASE_DIR / "prompts"

    @classmethod
    def init_dirs(cls):
        """初始化目录"""
        for dir_path in [cls.INPUTS_DIR, cls.OUTPUTS_DIR, cls.PROMPTS_DIR]:
            dir_path.mkdir(exist_ok=True)


class InputReader:
    """多格式输入读取器"""

    @staticmethod
    def read_text(file_path: Path) -> str:
        """读取文本文件"""
        ext = file_path.suffix.lower()
        if ext == ".pdf":
            return InputReader._read_pdf(file_path)
        elif ext in [".docx", ".doc"]:
            return InputReader._read_docx(file_path)
        elif ext in [".xlsx", ".xls"]:
            return InputReader._read_xlsx(file_path)
        else:
            return file_path.read_text(encoding="utf-8")

    @staticmethod
    def _read_pdf(file_path: Path) -> str:
        try:
            import PyPDF2
            text = []
            with open(file_path, "rb") as f:
                reader = PyPDF2.PdfReader(f)
                for page in reader.pages:
                    text.append(page.extract_text())
            return "\n".join(text)
        except ImportError:
            return f"[PDF文件，请安装PyPDF2: pip install PyPDF2] {file_path}"

    @staticmethod
    def _read_docx(file_path: Path) -> str:
        try:
            from docx import Document
            doc = Document(file_path)
            return "\n".join([p.text for p in doc.paragraphs])
        except ImportError:
            return f"[DOCX文件，请安装python-docx: pip install python-docx] {file_path}"

    @staticmethod
    def _read_xlsx(file_path: Path) -> str:
        try:
            import openpyxl
            wb = openpyxl.load_workbook(file_path)
            text = []
            for sheet in wb.worksheets:
                text.append(f"--- Sheet: {sheet.title} ---")
                for row in sheet.iter_rows(values_only=True):
                    text.append("\t".join(str(cell) if cell else "" for cell in row))
            return "\n".join(text)
        except ImportError:
            return f"[XLSX文件，请安装openpyxl: pip install openpyxl] {file_path}"


class PromptLoader:
    """提示词加载器"""

    @staticmethod
    def load(name: str, **kwargs) -> str:
        """加载提示词模板并渲染"""
        prompt_file = Config.PROMPTS_DIR / f"{name}.md"
        if not prompt_file.exists():
            return f"提示词文件不存在: {prompt_file}"
        content = prompt_file.read_text(encoding="utf-8")
        for key, value in kwargs.items():
            content = content.replace(f"{{{{{key}}}}}", str(value))
        return content


class LLMClient:
    """LLM客户端"""

    def __init__(self):
        load_dotenv()
        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            raise ValueError("请设置环境变量 ANTHROPIC_API_KEY")
        self.client = Anthropic(api_key=api_key)
        self.model = os.getenv("ANTHROPIC_MODEL", "claude-3-5-sonnet-latest")
        self.temperature = float(os.getenv("ANTHROPIC_TEMPERATURE", "0"))
        self.max_tokens = int(os.getenv("ANTHROPIC_MAX_TOKENS", "16384"))

    def generate(self, prompt: str, system_prompt: str = "你是一个专业的软件测试专家。") -> str:
        """调用LLM生成内容"""
        response = self.client.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            temperature=self.temperature,
            system=system_prompt,
            messages=[{"role": "user", "content": prompt}]
        )
        for block in response.content:
            if hasattr(block, 'text'):
                return block.text
            elif hasattr(block, 'type') and block.type == 'text':
                return block.text
        return str(response.content)


class TestCaseGenerator:
    """测试用例生成器主流程 - 支持完整评审工作流"""

    def __init__(self, output_name: str = None, clean_existing: bool = True):
        Config.init_dirs()
        self.llm = LLMClient()
        self.case_quality = CaseQualityService()
        self.timestamp = datetime.now().strftime("%Y%m%d")
        self.clean_existing = clean_existing
        self.quality_gate_rules = {
            "max_high_risk_open_items": 0,
            "max_duplicate_case_id": 0,
            "max_conflict_cases": 0,
            "min_traceability_coverage": 0.95
        }
        if output_name:
            safe_name = re.sub(r'[\\/*?:"<>|]', '_', output_name)
            self.output_dir = Config.OUTPUTS_DIR / f"{self.timestamp}_{safe_name}"
        else:
            self.output_dir = Config.OUTPUTS_DIR / f"{self.timestamp}_未命名产品"
        if self.output_dir.exists() and self.clean_existing:
            import shutil
            shutil.rmtree(self.output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def run_review_pipeline(self, source_dir: Path = None) -> Dict[str, str]:
        """执行完整的测试用例评审工作流"""
        if not source_dir:
            source_dir = self.output_dir

        print("=" * 60)
        print("测试用例评审工作流")
        print("=" * 60)

        # 读取源文件
        print("\n📄 读取源文件...")
        analysis_file = source_dir / "01_requirement_analysis.md"
        test_cases_file = source_dir / "03_test_cases.md"
        review_file = source_dir / "04_case_review.md"

        if not all(f.exists() for f in [analysis_file, test_cases_file, review_file]):
            print("❌ 源文件不完整，请确保已经运行过初版生成流程")
            return None

        analysis = analysis_file.read_text(encoding="utf-8")
        test_cases = test_cases_file.read_text(encoding="utf-8")
        review = review_file.read_text(encoding="utf-8")
        test_points_file = source_dir / "02_test_points.md"
        test_points = ""
        if test_points_file.exists():
            test_points = test_points_file.read_text(encoding="utf-8")

        product_name = self._resolve_product_name(source_dir)
        results = {
            "product_name": product_name,
            "analysis": analysis,
            "test_cases": test_cases,
            "review": review
        }

        # 1. 统一任务规划（修改 + 补充）
        print("\n📝 步骤1: 规划用例变更任务...")
        results["task_list"] = self._plan_modify_tasks(
            test_cases, results["review"], analysis=analysis, test_points=test_points
        )
        self._save_output("06_task_list.md", results["task_list"])

        baseline_validation = self.case_quality.validate_cases(
            test_points,
            test_cases,
            min_total=self.case_quality.count_case_blocks(test_cases),
        )
        coverage_baseline = baseline_validation["coverage"]
        missing_modules_baseline = baseline_validation["missing_modules"]
        results["supplement_task_list"] = self._plan_supplement_tasks(
            modified_test_cases=test_cases,
            review=results["review"],
            analysis=analysis,
            test_points=test_points,
            modify_task_list=results["task_list"],
            module_gap_summary=(
                f"期望模块数: {len(baseline_validation['expected_modules'])}\n"
                f"缺失模块: {', '.join(missing_modules_baseline) or '无'}"
            ),
            point_coverage_summary=self.case_quality.format_point_coverage_summary(coverage_baseline) if coverage_baseline else "（无覆盖信息）",
        )
        self._save_output("08_supplement_task_list.md", results["supplement_task_list"])

        # 2. 统一执行变更（修改 + 补充）
        print("🔧 步骤2: 执行用例修改与补充...")
        original_count = self.case_quality.count_case_blocks(test_cases)
        coverage_gap_count = sum(len(v) for v in ((coverage_baseline.get("unmatched_points", {}) or {}).values()))
        required_new_cases = max(
            self.case_quality.estimate_required_new_cases(results.get("supplement_task_list", "")),
            len(missing_modules_baseline),
            coverage_gap_count,
        )
        supplement_cap = int(os.getenv("MAX_SUPPLEMENT_NEW_CASES_PER_CALL", "60"))
        if supplement_cap > 0 and required_new_cases > supplement_cap:
            print(
                f"ℹ️  补充用例期望数 {required_new_cases} 超过单次上限 {supplement_cap}，"
                f"已截断（可通过环境变量 MAX_SUPPLEMENT_NEW_CASES_PER_CALL 调整）；"
                f"剩余缺口由 repair/后续迭代补齐。"
            )
            required_new_cases = supplement_cap
        merged_task_list = (
            "## 修改任务\n"
            f"{results.get('task_list', '').strip()}\n\n"
            "## 补充任务\n"
            f"{results.get('supplement_task_list', '').strip()}"
        )
        raw_modified = self._apply_review_changes(
            test_cases=test_cases,
            analysis=analysis,
            test_points=test_points,
            task_list=merged_task_list,
            required_min_new_cases=required_new_cases,
        )
        results["modified_cases"] = self._merge_preserve_case_ids(test_cases, raw_modified)
        modified_validation = self.case_quality.validate_cases(
            test_points,
            results["modified_cases"],
            min_total=original_count + required_new_cases,
        )
        if not modified_validation["passed"]:
            print(f"🛠️  变更结果未达标，执行统一修复：{'; '.join(modified_validation['issues'])}")
            repaired_modified = self._repair_test_cases_once(
                original_test_cases=test_cases,
                current_test_cases=modified_validation["fixed_cases"],
                test_points=test_points,
                task_list=merged_task_list,
                analysis=analysis,
                module_check_summary=modified_validation["module_summary"],
                point_coverage_summary=modified_validation["point_coverage_summary"],
            )
            modified_validation = self.case_quality.validate_cases(
                test_points,
                repaired_modified,
                min_total=original_count + required_new_cases,
            )
            if not modified_validation["passed"]:
                print(f"⚠️  修改阶段仍未完全达标，继续执行后续流程：{'; '.join(modified_validation['issues'])}")

        results["modified_cases"] = modified_validation["fixed_cases"]
        results["modified_case_count_check"] = modified_validation["count_check"]
        results["modified_case_stats"] = modified_validation["stats"]
        results["supplemented_cases"] = results["modified_cases"]
        results["supplement_case_count_check"] = modified_validation["count_check"]
        results["supplement_case_stats"] = modified_validation["stats"]
        self._save_output("07_modified_test_cases.md", results["modified_cases"])

        # 3. 复核去重与冲突（内部步骤，不单独输出文件）
        print("🧹 步骤3: 复核去重与冲突...")
        dedup_report, cleaned_cases = self._deduplicate_and_check_conflicts(results["modified_cases"])
        results["dedup_conflict_report"] = dedup_report
        cleaned_checked, cleaned_count = self.case_quality.ensure_case_count_consistency(cleaned_cases)
        rebuilt_cleaned, cleaned_stats, _ = self.case_quality.enforce_summary_consistency(cleaned_checked)
        results["cleaned_cases"] = rebuilt_cleaned
        results["cleaned_case_count_check"] = cleaned_count
        results["cleaned_case_stats"] = cleaned_stats
        self._save_output("10_dedup_conflict_report.md", results["dedup_conflict_report"])

        # 4. 生成V2追溯矩阵
        print("🔗 步骤4: 生成V2追溯矩阵...")
        results["traceability_v2"] = self._build_traceability_matrix(
            analysis, source_dir / "02_test_points.md", cleaned_cases)
        self._save_output("11_traceability_v2.md", results["traceability_v2"])

        # 5. 质量门禁检查
        print("🚦 步骤5: 质量门禁检查...")
        cleaned_coverage = self.case_quality.evaluate_point_coverage(test_points, rebuilt_cleaned)
        code_coverage_ratio = float(cleaned_coverage.get("coverage_ratio", 0.0))
        gate_result = self._evaluate_quality_gate(
            results["task_list"],
            results["dedup_conflict_report"],
            results["traceability_v2"],
            code_coverage=code_coverage_ratio,
        )
        results["quality_gate"] = gate_result["content"]
        results["quality_gate_passed"] = gate_result["passed"]
        self._save_output("12_quality_gate.md", results["quality_gate"])
        if not gate_result["passed"]:
            print("⚠️  质量门禁未通过，但继续完成导出流程（V2版本）。")
        else:
            print("✅ 质量门禁通过。")

        # 6. 重新生成测试报告（V2版本）
        print("📊 步骤6: 生成V2版本测试报告...")
        results["final_report"] = self._generate_v2_test_report(
            results["cleaned_cases"],
            analysis,
            review,
            product_name,
            test_points=test_points,
            traceability_matrix_v2=results.get("traceability_v2", ""),
            quality_gate=results.get("quality_gate", ""),
            task_list=results.get("task_list", ""),
            dedup_conflict_report=results.get("dedup_conflict_report", ""),
            review_enhanced=results.get("review", review),
            case_count_check=results.get("cleaned_case_count_check", {}),
            modified_case_count_check=results.get("modified_case_count_check", {}),
            supplement_task_list=results.get("supplement_task_list", ""),
        )
        # V2 最终报告只落盘到已评审目录（避免重复写入主目录）

        # 7. 创建已评审输出目录并导出格式文件
        print("\n📦 步骤7: 创建已评审输出目录...")
        self.reviewed_dir = source_dir / "已评审"
        self.reviewed_dir.mkdir(parents=True, exist_ok=True)

        print("🔄 步骤8: 导出已评审版本文件...")
        self._export_reviewed_version(results, source_dir)

        print(f"\n✅ 评审工作流完成！输出目录: {self.reviewed_dir}")
        return results

    def run_review_workflow(self, source_dir: Path = None) -> Dict[str, str]:
        """兼容旧接口：转发到 run_review_pipeline"""
        return self.run_review_pipeline(source_dir)

    def _execute_case_change_mode(
        self,
        mode: str,
        test_cases: str,
        analysis: str = "",
        review: str = "",
        test_points: str = "",
        task_list: str = "",
        original_test_cases: str = "",
        current_test_cases: str = "",
        required_min_new_cases: int = 0,
        module_gap_summary: str = "",
        point_coverage_summary: str = "",
        module_check_summary: str = "",
        reference_task_list: str = "",
    ) -> str:
        """统一变更提示词：规划、修改补充执行、统一修复"""
        if mode not in ("plan_modify", "plan_supplement", "apply_all", "repair"):
            raise ValueError(f"不支持的变更模式: {mode}")
        mode_label_map = {
            "plan_modify": "修改任务清单",
            "plan_supplement": "补充任务清单",
            "apply_all": "执行修改与补充",
            "repair": "统一修复",
        }
        skip = "（本模式不使用此字段）"
        if mode == "plan_modify":
            kwargs = dict(
                test_cases=test_cases, review=review, analysis=analysis,
                test_points=test_points or skip,
                task_list=skip, original_test_cases=skip, current_test_cases=skip,
                required_min_new_cases=0, reference_task_list=skip,
                module_gap_summary=skip, point_coverage_summary=skip, module_check_summary=skip,
            )
        elif mode == "plan_supplement":
            kwargs = dict(
                test_cases=test_cases, review=review, analysis=analysis,
                test_points=test_points or skip,
                task_list=skip, original_test_cases=skip, current_test_cases=skip,
                required_min_new_cases=0,
                reference_task_list=reference_task_list or "（无）",
                module_gap_summary=module_gap_summary or "（无模块缺口）",
                point_coverage_summary=point_coverage_summary or "（无覆盖缺口）",
                module_check_summary=skip,
            )
        elif mode == "apply_all":
            kwargs = dict(
                test_cases=test_cases, review=skip, analysis=analysis,
                test_points=test_points or skip,
                task_list=task_list or "（无）",
                original_test_cases=skip, current_test_cases=skip,
                required_min_new_cases=required_min_new_cases,
                reference_task_list=skip,
                module_gap_summary=skip, point_coverage_summary=skip, module_check_summary=skip,
            )
        else:  # repair
            kwargs = dict(
                test_cases=test_cases, review=skip, analysis=analysis,
                test_points=test_points or skip,
                task_list=task_list or "（无）",
                original_test_cases=original_test_cases or test_cases,
                current_test_cases=current_test_cases or test_cases,
                required_min_new_cases=0, reference_task_list=skip,
                module_gap_summary=skip,
                point_coverage_summary=point_coverage_summary or "（无覆盖缺口）",
                module_check_summary=module_check_summary or "（无）",
            )
        prompt = PromptLoader.load(
            "manage_case_changes",
            change_mode=mode,
            change_mode_label=mode_label_map[mode],
            **kwargs,
        )
        return self.llm.generate(prompt, "你是一位资深测试专家，负责测试用例变更规划与执行。")

    def _plan_modify_tasks(self, test_cases: str, review: str, analysis: str = "", test_points: str = "") -> str:
        """创建修改任务清单"""
        return self._execute_case_change_mode(
            mode="plan_modify",
            test_cases=test_cases,
            review=review,
            analysis=analysis,
            test_points=test_points,
        )

    def _plan_supplement_tasks(
        self,
        modified_test_cases: str,
        review: str,
        analysis: str,
        test_points: str,
        modify_task_list: str,
        module_gap_summary: str = "",
        point_coverage_summary: str = "",
    ) -> str:
        """在修改完成后独立生成「补充任务清单」（仅新增/补充类任务）"""
        return self._execute_case_change_mode(
            mode="plan_supplement",
            test_cases=modified_test_cases,
            review=review,
            analysis=analysis,
            test_points=test_points,
            reference_task_list=modify_task_list,
            module_gap_summary=module_gap_summary,
            point_coverage_summary=point_coverage_summary,
        )

    def _apply_review_changes(
        self,
        test_cases: str,
        analysis: str,
        test_points: str,
        task_list: str,
        required_min_new_cases: int = 0,
    ) -> str:
        """统一执行评审变更：同时完成修改与补充"""
        return self._execute_case_change_mode(
            mode="apply_all",
            test_cases=test_cases,
            analysis=analysis,
            test_points=test_points,
            task_list=task_list,
            required_min_new_cases=required_min_new_cases,
        )

    def _repair_test_cases_once(
        self,
        original_test_cases: str,
        current_test_cases: str,
        test_points: str,
        task_list: str,
        analysis: str,
        module_check_summary: str = "",
        point_coverage_summary: str = "",
    ) -> str:
        """统一修复测试用例：完整性、模块一致、覆盖缺口"""
        return self._execute_case_change_mode(
            mode="repair",
            test_cases=current_test_cases,
            original_test_cases=original_test_cases,
            current_test_cases=current_test_cases,
            test_points=test_points,
            task_list=task_list,
            analysis=analysis,
            module_check_summary=module_check_summary,
            point_coverage_summary=point_coverage_summary,
        )

    @staticmethod
    def _aggregate_test_point_sections_by_module(raw: List[Tuple[str, str]]) -> List[Tuple[str, str]]:
        """
        同一规范化模块名出现多次时合并段落（避免 dict 后写覆盖前写导致补充生成丢段）。
        顺序保持为首次出现的模块顺序。
        """
        merged: Dict[str, str] = {}
        order: List[str] = []
        for name, block in raw:
            b = (block or "").strip()
            if name not in merged:
                merged[name] = b
                order.append(name)
            elif b:
                prev = merged[name].rstrip()
                merged[name] = prev + ("\n\n---\n\n" + b if prev else b)
        return [(n, merged[n]) for n in order]

    @staticmethod
    def _extract_module_sections_from_test_points(test_points_md: str) -> List[Tuple[str, str]]:
        """
        按“## 模块X：模块名”切分测试点，返回 [(模块名, 模块完整段落), ...]
        自动排除末尾的"模块清单摘要"段落；同名模块多段自动合并。
        """
        summary_match = re.search(r"^\s*#{2,3}\s*模块清单摘要", test_points_md, flags=re.MULTILINE)
        effective_end = summary_match.start() if summary_match else len(test_points_md)
        effective_text = test_points_md[:effective_end]

        matches = list(re.finditer(r"^\s*##+\s*模块[一二三四五六七八九十0-9]*[:：]\s*(.+?)\s*$", effective_text, flags=re.MULTILINE))
        raw_sections: List[Tuple[str, str]] = []
        if not matches:
            return raw_sections
        for idx, m in enumerate(matches):
            module_name = CaseQualityService.normalize_module_name(m.group(1).strip())
            start = m.start()
            end = matches[idx + 1].start() if idx + 1 < len(matches) else effective_end
            block = effective_text[start:end].strip()
            raw_sections.append((module_name, block))
        return TestCaseGenerator._aggregate_test_point_sections_by_module(raw_sections)

    def _build_case_stats_markdown(self, md_content: str, title: str) -> str:
        stats = self.case_quality.calculate_case_stats(md_content)
        totals = stats.get("totals", {})
        lines = [
            f"## {title}",
            "",
            "| 维度 | 数量 |",
            "|------|------|",
            f"| P0 | {totals.get('P0',0)} |",
            f"| P1 | {totals.get('P1',0)} |",
            f"| P2 | {totals.get('P2',0)} |",
            f"| 总计 | {totals.get('total',0)} |",
        ]
        for module, c in stats.get("modules", {}).items():
            lines.append(f"| 模块-{module} | {c.get('total',0)} |")
        return "\n".join(lines)

    def _generate_v2_test_report(
        self,
        test_cases: str,
        analysis: str,
        review: str,
        product_name: str,
        test_points: str = "",
        traceability_matrix_v2: str = "",
        quality_gate: str = "",
        task_list: str = "",
        dedup_conflict_report: str = "",
        review_enhanced: str = "",
        case_count_check: Dict[str, int] = None,
        modified_case_count_check: Dict[str, int] = None,
        supplement_task_list: str = "",
    ) -> str:
        """生成V2版本的测试报告"""
        analysis_for_report = analysis or ""
        if task_list:
            analysis_for_report += "\n\n## 修改任务清单（摘要）\n" + task_list
        if supplement_task_list:
            analysis_for_report += "\n\n## 补充任务清单（独立步骤）\n" + supplement_task_list
        if traceability_matrix_v2:
            analysis_for_report += "\n\n## 追溯矩阵（V2详细）\n" + traceability_matrix_v2
        if dedup_conflict_report:
            analysis_for_report += "\n\n## 去重与冲突检测（摘要）\n" + dedup_conflict_report
        if quality_gate:
            analysis_for_report += "\n\n## 质量门禁（摘要）\n" + quality_gate
        if review_enhanced:
            analysis_for_report += "\n\n## 评审摘要\n" + review_enhanced
        if case_count_check:
            analysis_for_report += (
                "\n\n## 用例数量一致性检查\n"
                f"- 汇总表声明数量：{case_count_check.get('declared', -1)}\n"
                f"- 实际解析用例数量：{case_count_check.get('actual', -1)}\n"
                f"- 检查结论：{'一致' if case_count_check.get('declared', -1) == case_count_check.get('actual', -1) else '已自动修正'}\n"
            )
        if modified_case_count_check:
            analysis_for_report += (
                "\n\n## 修改后用例数量一致性检查（07）\n"
                f"- 汇总表声明数量：{modified_case_count_check.get('declared', -1)}\n"
                f"- 实际解析用例数量：{modified_case_count_check.get('actual', -1)}\n"
                f"- 检查结论：{'一致' if modified_case_count_check.get('declared', -1) == modified_case_count_check.get('actual', -1) else '已自动修正'}\n"
            )
        analysis_for_report += "\n\n" + self._build_case_stats_markdown(
            test_cases, "最终用例统计（自动校验）"
        )

        prompt = PromptLoader.load("generate_test_report",
            product_name=product_name,
            timestamp=self.timestamp,
            analysis=analysis_for_report,
            test_points=test_points,
            test_cases=test_cases,
            review=review_enhanced or review,
        )
        return self.llm.generate(prompt, "你是一位专业的测试报告撰写专家，负责生成V2版本的测试报告。")

    @staticmethod
    def _resolve_product_name(source_dir: Path) -> str:
        """从 metadata 或目录名推断产品名"""
        metadata_file = source_dir / "metadata.json"
        if metadata_file.exists():
            try:
                metadata = json.loads(metadata_file.read_text(encoding="utf-8"))
                name = metadata.get("product_name")
                if name:
                    return name
            except Exception:
                pass
        dir_name = source_dir.name
        # 兼容 YYYYMMDD_产品名 命名
        if "_" in dir_name:
            return dir_name.split("_", 1)[1]
        return dir_name

    @staticmethod
    def _extract_markdown_section(md_content: str, heading: str) -> str:
        """
        从 Markdown 中提取指定标题章节（包含标题行）。
        """
        if not md_content or not heading:
            return ""
        pattern = rf"({re.escape(heading)}[\s\S]*?)(?=\n###\s+|\n##\s+|\n#\s+|$)"
        m = re.search(pattern, md_content)
        return m.group(1).strip() if m else ""

    def _build_traceability_matrix(self, analysis: str, test_points_file: Path, test_cases: str) -> str:
        """生成需求-测试点-用例追溯矩阵"""
        test_points = ""
        if test_points_file.exists():
            test_points = test_points_file.read_text(encoding="utf-8")
        prompt = PromptLoader.load(
            "build_traceability_matrix",
            analysis=analysis,
            test_points=test_points,
            test_cases=test_cases
        )
        return self.llm.generate(prompt, "你是一位注重可追溯性的测试架构师。")

    @staticmethod
    def _normalize_text(value: str) -> str:
        return re.sub(r"\s+", "", (value or "").lower())

    @staticmethod
    def _extract_case_title(case_block: str) -> str:
        m = re.search(r"\|\s*用例标题\s*\|\s*(.+?)\s*\|", case_block)
        return m.group(1).strip() if m else ""

    @staticmethod
    def _iter_case_blocks_ordered(md_content: str) -> List[Tuple[str, str]]:
        """按文档顺序解析用例块，返回 [(用例ID, 完整块含标题行), ...]。"""
        case_pattern = r"(#### 用例ID：(TC-\S+)\s*[\s\S]*?)(?=^#### 用例ID：|\Z)"
        return [
            (m.group(2).strip(), m.group(1))
            for m in re.finditer(case_pattern, md_content or "", flags=re.MULTILINE)
        ]

    def _merge_preserve_case_ids(self, original_md: str, new_md: str) -> str:
        """
        以 apply_all 输出为主，若初版中存在而新版缺失的用例 ID，将初版块追加到文末并重建汇总。
        缓解单次输出超长截断或模型误删导致的用例数回退。
        """
        orig_list = self._iter_case_blocks_ordered(original_md)
        new_list = self._iter_case_blocks_ordered(new_md)
        if not new_list:
            if orig_list:
                print("⚠️  apply_all 输出未解析到任何用例块，保留初版用例")
                return original_md
            return new_md or ""
        seen = set()
        merged_blocks: List[str] = []
        for cid, block in new_list:
            if cid not in seen:
                seen.add(cid)
                merged_blocks.append(block)
        restored = 0
        for cid, block in orig_list:
            if cid not in seen:
                seen.add(cid)
                merged_blocks.append(block)
                restored += 1
        if restored:
            print(f"⚠️  apply_all 遗漏 {restored} 条用例（按 ID），已从初版末尾回填")
        body = "\n\n---\n\n".join(merged_blocks)
        merged_md = "### 测试用例汇总\n\n---\n\n" + body
        merged_md, _, _ = self.case_quality.enforce_summary_consistency(merged_md)
        return merged_md

    def _deduplicate_and_check_conflicts(self, test_cases_md: str) -> Tuple[str, str]:
        """确定性去重并检测冲突，返回报告和清洗后的Markdown"""
        case_pattern = r"(#### 用例ID：(TC-\S+)\s*[\s\S]*?)(?=^#### 用例ID：|\Z)"
        matches = list(re.finditer(case_pattern, test_cases_md, flags=re.MULTILINE))
        if not matches:
            report = (
                "# 去重与冲突检测报告\n\n"
                "- 重复用例ID数：0\n"
                "- 冲突用例数：0\n"
                "- 标题疑似重复数：0\n"
                "- 冲突/异常用例ID清单：无\n\n"
                "## 处理策略\n未检测到可解析用例块，保持原文。"
            )
            return report, test_cases_md

        seen_ids = set()
        duplicate_id_count = 0
        conflict_ids = set()
        kept_blocks = []
        title_index: Dict[str, List[str]] = {}

        for m in matches:
            full_block = m.group(1)
            case_id = m.group(2).strip()
            if case_id in seen_ids:
                duplicate_id_count += 1
                conflict_ids.add(case_id)
                continue
            seen_ids.add(case_id)
            kept_blocks.append((case_id, full_block))

            # 结构冲突检查
            if "| 字段 | 内容 |" not in full_block or "| 步骤序号 | 测试步骤 | 预期结果 |" not in full_block:
                conflict_ids.add(case_id)
            title = self._extract_case_title(full_block)
            if title:
                key = self._normalize_text(title)
                title_index.setdefault(key, []).append(case_id)

        title_dup_count = 0
        for ids in title_index.values():
            if len(ids) > 1:
                title_dup_count += len(ids) - 1
                for cid in ids:
                    conflict_ids.add(cid)

        # 重建文档：按保留顺序拼接并统一汇总
        cleaned_body = "\n\n---\n\n".join(block for _, block in kept_blocks)
        cleaned_md = "### 测试用例汇总\n\n---\n\n" + cleaned_body
        cleaned_md, _, _ = self.case_quality.enforce_summary_consistency(cleaned_md)

        conflict_count = len(conflict_ids)
        conflict_id_list = "无" if not conflict_ids else "，".join(sorted(conflict_ids))
        report = (
            "# 去重与冲突检测报告\n\n"
            f"- 重复用例ID数：{duplicate_id_count}\n"
            f"- 冲突用例数：{conflict_count}\n"
            f"- 标题疑似重复数：{title_dup_count}\n"
            f"- 冲突/异常用例ID清单：{conflict_id_list}\n\n"
            "## 处理策略\n"
            "已按用例ID保留首次出现的用例块，删除后续重复块；并标记结构异常与标题疑似重复项供后续修复。"
        )
        return report, cleaned_md

    def _evaluate_quality_gate(self, task_list: str, dedup_report: str, traceability: str,
                              code_coverage: float = -1.0) -> Dict[str, object]:
        """评估质量门禁（确定性代码实现）"""
        unresolved = len(re.findall(r'未解决|待确认|待处理', task_list))
        dup_count = self._extract_metric(dedup_report, "重复用例ID数")
        conflict_count = self._extract_metric(dedup_report, "冲突用例数")
        coverage = code_coverage if code_coverage >= 0 else self._extract_coverage(traceability)
        passed = (
            unresolved <= self.quality_gate_rules["max_high_risk_open_items"] and
            dup_count <= self.quality_gate_rules["max_duplicate_case_id"] and
            conflict_count <= self.quality_gate_rules["max_conflict_cases"] and
            coverage >= self.quality_gate_rules["min_traceability_coverage"]
        )
        status = "通过" if passed else "未通过"
        content = (
            "# 质量门禁检查结果\n\n"
            f"- 门禁状态：{status}\n"
            f"- 高风险待处理项：{unresolved}\n"
            f"- 重复用例ID数：{dup_count}\n"
            f"- 冲突用例数：{conflict_count}\n"
            f"- 追溯覆盖率：{float(coverage):.2%}\n\n"
            "## 门禁规则\n"
            f"- 高风险待处理项 <= {self.quality_gate_rules['max_high_risk_open_items']}\n"
            f"- 重复用例ID数 <= {self.quality_gate_rules['max_duplicate_case_id']}\n"
            f"- 冲突用例数 <= {self.quality_gate_rules['max_conflict_cases']}\n"
            f"- 追溯覆盖率 >= {self.quality_gate_rules['min_traceability_coverage']:.0%}\n"
            "\n## 备注\n门禁由确定性规则计算，不依赖模型输出。\n"
        )
        return {"passed": passed, "content": content}

    @staticmethod
    def _extract_metric(report: str, metric_name: str) -> int:
        match = re.search(rf'{re.escape(metric_name)}：\s*(\d+)', report)
        return int(match.group(1)) if match else 0

    @staticmethod
    def _extract_coverage(traceability: str) -> float:
        percent_match = re.search(r'覆盖率[^\d]*(\d+(?:\.\d+)?)\s*%', traceability)
        if percent_match:
            return float(percent_match.group(1)) / 100.0
        ratio_match = re.search(r'覆盖率[^\d]*(0\.\d+|1(?:\.0+)?)', traceability)
        if ratio_match:
            return float(ratio_match.group(1))
        return 0.0

    @staticmethod
    def _sha256_text(value: str) -> str:
        return hashlib.sha256(value.encode("utf-8")).hexdigest()

    def _build_reproducibility_metadata(self, product_doc: str) -> Dict[str, object]:
        prompt_hashes = {}
        for prompt_file in Config.PROMPTS_DIR.glob("*.md"):
            try:
                prompt_hashes[prompt_file.name] = self._sha256_text(prompt_file.read_text(encoding="utf-8"))
            except Exception:
                prompt_hashes[prompt_file.name] = "read_error"
        return {
            "llm": {
                "provider": "anthropic",
                "model": self.llm.model,
                "temperature": self.llm.temperature,
                "max_tokens": self.llm.max_tokens
            },
            "input_hash": self._sha256_text(product_doc),
            "prompt_hashes": prompt_hashes
        }

    def _export_reviewed_version(self, results: dict, source_dir: Path):
        """导出已评审版本的格式文件"""
        import shutil
        # 清理旧的已评审目录，避免历史文件残留导致误解/干扰
        if self.reviewed_dir.exists():
            shutil.rmtree(self.reviewed_dir)
        self.reviewed_dir.mkdir(parents=True, exist_ok=True)

        # 已评审目录：只写入最终用例与最终报告（不依赖 source_dir 的 V2 中间文件）
        cleaned_cases = results.get("cleaned_cases") or results.get("supplemented_cases") or ""
        final_report = results.get("final_report") or ""
        if not cleaned_cases:
            raise ValueError("缺少清洗后的测试用例内容（cleaned_cases 为空）")

        (self.reviewed_dir / "03_test_cases.md").write_text(cleaned_cases, encoding="utf-8")
        (self.reviewed_dir / "05_test_report.md").write_text(final_report, encoding="utf-8")

        # 导出Excel/CSV/Word格式
        exporter = TestCaseExporter(source_dir, self.reviewed_dir)
        test_cases = TestCaseExporter.parse_test_cases_from_markdown(cleaned_cases)

        safe_name = re.sub(r'[\\/*?:"<>|]', '_', results.get("product_name", "未命名产品"))
        exporter.export_test_cases_to_excel(test_cases, f"{safe_name}_测试用例_已评审.xlsx")
        exporter.export_test_cases_to_csv(test_cases, f"{safe_name}_测试用例_已评审.csv")

        report_content = final_report
        exporter.export_test_report_to_docx(report_content, f"{safe_name}_测试报告_已评审.docx")

        # 保存V2版本的元数据
        metadata = {
            "product_name": results.get("product_name", safe_name),
            "timestamp": self.timestamp,
            "version": "V2.0",
            "status": "已评审优化",
            "source_dir": str(source_dir),
            "output_dir": str(self.reviewed_dir),
            "workflow_gate_passed": bool(results.get("quality_gate_passed", True))
        }
        (self.reviewed_dir / "metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")

    def run_generation_pipeline(self, product_doc: str, product_name: str = "未命名产品") -> Dict[str, str]:
        """执行完整流程 - 初版只输出Markdown格式"""
        results = {
            "product_name": product_name,
            "timestamp": self.timestamp,
        }

        # 1. 需求分析
        print("📋 步骤1: 需求分析...")
        results["analysis"] = self._analyze_requirements(product_doc)
        self._save_output("01_requirement_analysis.md", results["analysis"])

        # 2. 测试点生成
        print("🎯 步骤2: 生成测试点...")
        results["test_points"] = self._generate_test_points(results["analysis"])
        self._save_output("02_test_points.md", results["test_points"])

        # 3. 测试用例撰写
        print("📝 步骤3: 撰写测试用例...")
        results["test_cases"] = self._generate_test_cases(results["test_points"], results["analysis"])
        v1_validation = self.case_quality.validate_cases(results["test_points"], results["test_cases"])
        if not v1_validation["passed"]:
            print(f"🛠️  初版用例未达标，执行一次统一修复：{'; '.join(v1_validation['issues'])}")
            repaired_v1 = self._repair_test_cases_once(
                original_test_cases=v1_validation["fixed_cases"],
                current_test_cases=v1_validation["fixed_cases"],
                test_points=results["test_points"],
                task_list="初版生成修复",
                analysis=results["analysis"],
                module_check_summary=v1_validation["module_summary"],
                point_coverage_summary=v1_validation["point_coverage_summary"],
            )
            v1_validation = self.case_quality.validate_cases(results["test_points"], repaired_v1)
            if not v1_validation["passed"]:
                print(f"⚠️  初版用例修复后仍未完全达标，继续执行后续流程：{'; '.join(v1_validation['issues'])}")

        results["test_cases"] = v1_validation["fixed_cases"]
        results["v1_case_count_check"] = v1_validation["count_check"]
        results["v1_case_stats"] = v1_validation["stats"]
        results["point_coverage"] = v1_validation["coverage"]
        self._save_output("03_test_cases.md", results["test_cases"])

        # 4. 用例评审
        print("🔍 步骤4: 用例评审...")
        module_validation = (
            f"期望模块数：{len(v1_validation['expected_modules'])}\n"
            f"期望模块：{', '.join(v1_validation['expected_modules'])}\n"
            f"实际模块数：{len(v1_validation['stats'].get('modules', {}))}\n"
            f"实际模块：{', '.join(v1_validation['stats'].get('modules', {}).keys())}\n"
            f"缺失模块：{', '.join(v1_validation['missing_modules']) or '无'}"
        )
        results["review"] = self._review_test_cases(
            results["test_cases"],
            test_points=results["test_points"],
            module_validation=module_validation,
            point_coverage_summary=self.case_quality.format_point_coverage_summary(results.get("point_coverage", {})),
        )
        self._save_output("04_case_review.md", results["review"])

        # 5. 生成测试报告（把“其余内容”整合进报告）
        print("📊 步骤5: 生成测试报告...")
        # 内部生成，但不单独输出文件（避免初版目录冗余）
        results["requirement_questions"] = self._extract_markdown_section(
            results.get("analysis", ""),
            "### 6. 需求澄清与冻结建议"
        )
        results["traceability_matrix"] = self._build_traceability_matrix(
            results["analysis"], self.output_dir / "02_test_points.md", results["test_cases"]
        )
        results["report"] = self._generate_test_report(results)
        self._save_output("05_test_report.md", results["report"])

        reproducibility = self._build_reproducibility_metadata(product_doc)
        # 8. 保存元数据（初版：不导出Excel/Word）
        self._save_output("metadata.json", json.dumps({
            "product_name": product_name,
            "timestamp": self.timestamp,
            "version": "V1.0",
            "status": "初版 - 等待评审",
            "output_dir": str(self.output_dir),
            "reproducibility": reproducibility
        }, ensure_ascii=False, indent=2))

        print(f"\n✅ 初版生成完成！输出目录: {self.output_dir}")
        print("💡 提示：初版只包含 Markdown 格式文件。")
        print("💡 请评审后使用 export_optimized_files.py 导出 Excel/Word 格式。")

        results["output_dir"] = str(self.output_dir)
        return results

    def run(self, product_doc: str, product_name: str = "未命名产品") -> Dict[str, str]:
        """兼容旧接口：转发到 run_generation_pipeline"""
        return self.run_generation_pipeline(product_doc, product_name)

    def _analyze_requirements(self, product_doc: str) -> str:
        """需求分析"""
        prompt = PromptLoader.load("analyze_requirements", product_doc=product_doc)
        return self.llm.generate(prompt)

    def _generate_test_points(self, analysis: str) -> str:
        """测试点生成"""
        prompt = PromptLoader.load("generate_test_points", analysis=analysis)
        return self.llm.generate(prompt)

    def _generate_test_cases(self, test_points: str, analysis: str) -> str:
        """测试用例撰写（按模块分批生成，避免长文截断导致缺模块）"""
        expected_modules = self.case_quality.extract_modules_from_test_points(test_points)
        module_list_str = self._format_module_list(expected_modules)

        module_sections = self._extract_module_sections_from_test_points(test_points)
        if not module_sections:
            prompt = PromptLoader.load(
                "generate_test_cases",
                test_points=test_points,
                analysis=analysis,
                module_list=module_list_str,
            )
            return self.llm.generate(prompt)

        section_dict = {name: block for name, block in module_sections}

        module_bodies: List[str] = []
        for idx, (module_name, module_points_block) in enumerate(module_sections, start=1):
            body = self._generate_single_module_cases(
                module_name, module_points_block, analysis, module_list_str, idx, len(module_sections)
            )
            if body.strip():
                module_bodies.append(body)

        merged = "\n\n---\n\n".join(module_bodies)
        if not merged.strip():
            prompt = PromptLoader.load(
                "generate_test_cases",
                test_points=test_points,
                analysis=analysis,
                module_list=module_list_str,
            )
            return self.llm.generate(prompt)

        merged_with_header = "### 测试用例汇总\n\n---\n\n" + merged
        rebuilt, _, _ = self.case_quality.enforce_summary_consistency(merged_with_header)

        missing = self.case_quality.missing_modules(rebuilt, expected_modules)
        if missing:
            print(f"   ⚠️ 合并后缺失 {len(missing)} 个模块，补充生成：{', '.join(missing)}")
            rebuilt = self._supplement_missing_modules(
                rebuilt, missing, section_dict, test_points, analysis, module_list_str
            )

        return rebuilt

    def _generate_single_module_cases(
        self, module_name: str, module_points_block: str,
        analysis: str, module_list_str: str, idx: int, total: int
    ) -> str:
        print(f"   - 生成模块 {idx}/{total}：{module_name}")
        scoped_analysis = (
            f"{analysis}\n\n"
            "【生成约束】\n"
            f"- 本次仅生成模块：{module_name}\n"
            "- 严禁生成其他模块的用例\n"
            "- 输出中若有汇总表，仅视为草稿，后续由系统统一重建\n"
            "\n【单批输出自检范围】（覆盖下方模板中“全清单”类自检）\n"
            f"- 仅校验当前模块「{module_name}」内的用例与草稿汇总；不要为清单中其它模块生成章节或空壳。\n"
            f"- 禁止输出 `### 模块X：` 且模块名称不是「{module_name}」的节标题。\n"
        )
        prompt = PromptLoader.load(
            "generate_test_cases",
            test_points=module_points_block,
            analysis=scoped_analysis,
            module_list=module_list_str,
        )
        module_output = self.llm.generate(prompt)
        return self.case_quality.extract_cases_body(module_output)

    def _supplement_missing_modules(
        self, current_cases: str, missing: List[str],
        section_dict: Dict[str, str], test_points: str,
        analysis: str, module_list_str: str
    ) -> str:
        """对缺失的模块逐个补充生成，并合并到已有用例中"""
        extra_bodies: List[str] = []
        for m_idx, m_name in enumerate(missing, start=1):
            points_block = section_dict.get(m_name, "")
            if not points_block:
                points_block = self._find_module_points_fuzzy(m_name, test_points)
            if not points_block:
                print(f"   ⚠️ 模块 {m_name} 无对应测试点，跳过")
                continue
            body = self._generate_single_module_cases(
                m_name, points_block, analysis, module_list_str, m_idx, len(missing)
            )
            if body.strip():
                extra_bodies.append(body)

        if extra_bodies:
            base = self.case_quality.extract_cases_body(current_cases)
            merged = base + "\n\n---\n\n" + "\n\n---\n\n".join(extra_bodies)
            merged_with_header = "### 测试用例汇总\n\n---\n\n" + merged
            rebuilt, _, _ = self.case_quality.enforce_summary_consistency(merged_with_header)
            return rebuilt
        return current_cases

    def _find_module_points_fuzzy(self, module_name: str, test_points: str) -> str:
        """当精确匹配失败时，通过关键字模糊查找模块的测试点段落"""
        norm = self.case_quality.normalize_module_name(module_name)
        sections = self._extract_module_sections_from_test_points(test_points)
        for name, block in sections:
            if norm in name or name in norm:
                return block
        return ""

    @staticmethod
    def _format_module_list(modules: List[str]) -> str:
        if not modules:
            return "（未检测到模块信息）"
        lines = [f"- 模块总数：{len(modules)}"]
        for i, m in enumerate(modules, start=1):
            lines.append(f"- 模块{i}：{m}")
        return "\n".join(lines)

    def _review_test_cases(self, test_cases: str, test_points: str = "",
                           module_validation: str = "", point_coverage_summary: str = "") -> str:
        """用例评审"""
        prompt = PromptLoader.load(
            "review_test_cases",
            test_cases=test_cases,
            test_points=test_points or "（未提供测试点文档）",
            module_validation=module_validation or "（未提供模块校验信息）",
            point_coverage_summary=point_coverage_summary or "（未提供覆盖校验信息）",
        )
        return self.llm.generate(prompt)

    def _generate_test_report(self, results: dict) -> str:
        """生成测试报告"""
        analysis_for_report = results.get("analysis", "")
        requirement_questions = results.get("requirement_questions", "")
        traceability_matrix = results.get("traceability_matrix", "")

        # 将“其余内容”整合到报告中：不新增额外文件，只把内容并入 analysis 摘要区域
        if requirement_questions:
            analysis_for_report += "\n\n## 需求澄清与冻结（摘要）\n" + requirement_questions
        if traceability_matrix:
            analysis_for_report += "\n\n## 追溯矩阵（摘要）\n" + traceability_matrix
        analysis_for_report += "\n\n" + self._build_case_stats_markdown(
            results.get("test_cases", ""), "初版用例统计（自动校验）"
        )

        prompt = PromptLoader.load("generate_test_report",
            product_name=results["product_name"],
            timestamp=results["timestamp"],
            analysis=analysis_for_report,
            test_points=results["test_points"],
            test_cases=results["test_cases"],
            review=results["review"],
        )
        return self.llm.generate(prompt)

    def _save_output(self, filename: str, content: str):
        """保存输出文件"""
        (self.output_dir / filename).write_text(content, encoding="utf-8")


def run_from_inputs():
    """简单运行函数：自动读取 inputs 目录下的需求文件并运行"""
    Config.init_dirs()

    input_files = list(Config.INPUTS_DIR.glob("*"))
    input_files = [f for f in input_files if f.is_file() and not f.name.startswith('.')]

    if not input_files:
        print(f"❌ 未找到需求文件！请将文件放入: {Config.INPUTS_DIR}")
        print(f"支持格式: .md, .txt, .pdf, .docx, .doc, .xlsx, .xls")
        return None

    if len(input_files) > 1:
        print(f"⚠️  找到多个文件，将处理第一个: {input_files[0].name}")
    else:
        print(f"✅ 找到文件: {input_files[0].name}")

    file_path = input_files[0]
    product_name = file_path.stem

    product_doc = InputReader.read_text(file_path)
    print(f"📦 产品名称: {product_name}")

    generator = TestCaseGenerator(output_name=product_name)
    results = generator.run_generation_pipeline(product_doc, product_name)
    return results


def main():
    """主入口"""
    parser = argparse.ArgumentParser(description="测试用例生成器")
    parser.add_argument("-f", "--file", help="产品文档文件路径")
    parser.add_argument("-t", "--text", help="直接输入产品文档文本")
    parser.add_argument("-n", "--name", default="未命名产品", help="产品名称")
    parser.add_argument("-a", "--auto", action="store_true", help="自动从 inputs 目录读取文件运行")

    args = parser.parse_args()

    if args.auto:
        run_from_inputs()
        return

    if not args.file and not args.text:
        print("使用方式:")
        print("  自动运行: python testcase_generator.py --auto")
        print("  从文件: python testcase_generator.py -f inputs/product.md -n 产品名")
        print("  直接输入: python testcase_generator.py -t \"产品文档内容...\" -n 产品名")
        sys.exit(1)

    if args.file:
        file_path = Path(args.file)
        if not file_path.is_absolute():
            file_path = Config.BASE_DIR / args.file
        product_doc = InputReader.read_text(file_path)
    else:
        product_doc = args.text

    generator = TestCaseGenerator(output_name=args.name)
    generator.run_generation_pipeline(product_doc, args.name)


if __name__ == "__main__":
    main()
