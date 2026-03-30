#!/usr/bin/env python3
"""
测试用例质量服务：负责一致性校验、统计与修复前检查。
"""
import re
from typing import Dict, List, Tuple


class CaseQualityService:
    """独立的测试用例质量校验与统计服务"""

    @staticmethod
    def parse_test_cases_from_markdown(md_content: str) -> List[Dict[str, str]]:
        test_cases = []
        case_pattern = r"#### 用例ID：(TC-\S+)\s*([\s\S]*?)(?=#### 用例ID：|$)"
        matches = re.finditer(case_pattern, md_content)
        for match in matches:
            case_id = match.group(1)
            case_content = match.group(2)
            table_match = re.search(r"\| 字段 \| 内容 \|[\s\S]*?(?=\n\n|$)", case_content)
            if not table_match:
                continue
            table_data = CaseQualityService._markdown_table_to_rows(table_match.group())
            if not table_data:
                continue
            case_info = {"用例ID": case_id}
            for row in table_data:
                if row.get("字段") and row.get("内容"):
                    case_info[row["字段"]] = row["内容"]
            steps_table_match = re.search(r"\| 步骤序号 \| 测试步骤 \| 预期结果 \|[\s\S]*?(?=\n\n|$)", case_content)
            if steps_table_match:
                steps_data = CaseQualityService._markdown_table_to_rows(steps_table_match.group())
                if steps_data:
                    steps_text = []
                    expected_text = []
                    for step_row in steps_data:
                        step_num = step_row.get("步骤序号", "")
                        step = step_row.get("测试步骤", "")
                        expected = step_row.get("预期结果", "")
                        if step:
                            steps_text.append(f"{step_num}. {step}")
                        if expected:
                            expected_text.append(f"{step_num}. {expected}")
                    if steps_text:
                        case_info["测试步骤"] = "\n".join(steps_text)
                    if expected_text:
                        case_info["预期结果"] = "\n".join(expected_text)
            test_cases.append(case_info)
        return test_cases

    @staticmethod
    def _markdown_table_to_rows(table_text: str) -> List[Dict[str, str]]:
        lines = table_text.strip().split("\n")
        if len(lines) < 3:
            return []
        headers = [cell.strip() for cell in lines[0].strip().split("|")[1:-1]]
        data = []
        for line in lines[2:]:
            line = line.strip()
            if not line or line.startswith("---"):
                continue
            cells = [cell.strip() for cell in line.split("|")[1:-1]]
            if len(cells) == len(headers):
                data.append(dict(zip(headers, cells)))
        return data

    @staticmethod
    def contains_placeholder_text(text: str) -> bool:
        patterns = [
            r"此处保留原有",
            r"保持不变",
            r"(?<![\u4e00-\u9fff])同上(?![\u4e00-\u9fff])",
            r"(?<![\u4e00-\u9fff])略(?![\u4e00-\u9fff])",
            r"(?<![\u4e00-\u9fff])示例(?![\u4e00-\u9fff])",
            r"(?<!\.)\.\.\.",
        ]
        return any(re.search(p, text) for p in patterns)

    @staticmethod
    def extract_summary_total(md_content: str) -> int:
        match = re.search(
            r"\|\s*\*\*?合计\*\*?\s*\|\s*\*\*?\d+\*\*?\s*\|\s*\*\*?\d+\*\*?\s*\|\s*\*\*?\d+\*\*?\s*\|\s*\*\*?(\d+)\*\*?",
            md_content
        )
        return int(match.group(1)) if match else -1

    @staticmethod
    def count_case_blocks(md_content: str) -> int:
        return len(re.findall(r"^#### 用例ID：TC-\S+", md_content, flags=re.MULTILINE))

    @staticmethod
    def extract_minutes(value: str) -> int:
        if not value:
            return 0
        m = re.search(r"(\d+)\s*分钟", str(value))
        return int(m.group(1)) if m else 0

    @staticmethod
    def normalize_module_name(module_name: str) -> str:
        name = (module_name or "").strip()
        name = re.sub(r"^\s*模块[一二三四五六七八九十0-9]+\s*[:：]\s*", "", name)
        return name.strip()

    def calculate_case_stats(self, md_content: str) -> Dict[str, Dict[str, int]]:
        parsed = self.parse_test_cases_from_markdown(md_content)
        modules: Dict[str, Dict[str, int]] = {}
        totals = {"P0": 0, "P1": 0, "P2": 0, "total": 0, "minutes": 0}
        for case in parsed:
            module = self.normalize_module_name(case.get("所属模块") or "未分类模块")
            prio = (case.get("优先级") or "P2").strip().upper()
            if prio not in ("P0", "P1", "P2"):
                prio = "P2"
            minutes = self.extract_minutes(case.get("预计执行时间", ""))
            if module not in modules:
                modules[module] = {"P0": 0, "P1": 0, "P2": 0, "total": 0, "minutes": 0}
            modules[module][prio] += 1
            modules[module]["total"] += 1
            modules[module]["minutes"] += minutes
            totals[prio] += 1
            totals["total"] += 1
            totals["minutes"] += minutes
        return {"modules": modules, "totals": totals}

    @staticmethod
    def build_summary_table(stats: Dict[str, Dict[str, int]]) -> str:
        lines = [
            "### 测试用例汇总",
            "| 模块 | P0用例数 | P1用例数 | P2用例数 | 总计 | 预计总耗时(分钟) |",
            "|------|----------|----------|----------|------|------------------|",
        ]
        modules = stats.get("modules", {})
        totals = stats.get("totals", {})
        for module, c in modules.items():
            lines.append(f"| {module} | {c['P0']} | {c['P1']} | {c['P2']} | {c['total']} | {c['minutes']} |")
        lines.append(
            f"| **合计** | **{totals.get('P0',0)}** | **{totals.get('P1',0)}** | **{totals.get('P2',0)}** | **{totals.get('total',0)}** | **{totals.get('minutes',0)}** |"
        )
        return "\n".join(lines)

    @staticmethod
    def strip_all_summary_sections(md_content: str) -> str:
        """
        移除「### 测试用例汇总」及其下连续的 Markdown 表行（以 | 开头）。
        不得用「\\n---\\n」作为汇总结束标记：正文里用例块之间也用 --- 分隔，会导致惰性匹配截断、丢失用例。
        """
        table_block = r"(?:^|\n)\s*#{2,3}\s*测试用例汇总\s*\n(?:[ \t]*\|[^\n]+\n)+"
        cleaned = md_content
        while True:
            new_c = re.sub(table_block, "\n", cleaned, count=1, flags=re.MULTILINE)
            if new_c == cleaned:
                break
            cleaned = new_c
            cleaned = re.sub(r"^\s*---\s*\n+", "", cleaned.lstrip())
        cleaned = re.sub(r"^\s*---\s*\n+", "", cleaned.lstrip())
        return re.sub(r"\n{3,}", "\n\n", cleaned).strip()

    def extract_cases_body(self, md_content: str) -> str:
        m = re.search(r"(^|\n)#{2,3}\s*模块(?!清单摘要)[^\n]*", md_content)
        if m:
            return md_content[m.start():].lstrip()
        return self.strip_all_summary_sections(md_content)

    def enforce_summary_consistency(self, md_content: str) -> Tuple[str, Dict[str, Dict[str, int]], bool]:
        stats = self.calculate_case_stats(md_content)
        summary = self.build_summary_table(stats)
        base = self.extract_cases_body(md_content)
        fixed = summary + "\n\n---\n\n" + base
        changed = fixed != md_content
        fixed2, count_info = self.ensure_case_count_consistency(fixed)
        if fixed2 != fixed:
            changed = True
        stats["count_check"] = count_info
        return fixed2, stats, changed

    def extract_modules_from_test_points(self, test_points: str) -> List[str]:
        summary_match = re.search(r"^\s*#{2,3}\s*模块清单摘要", test_points, flags=re.MULTILINE)
        effective_text = test_points[:summary_match.start()] if summary_match else test_points
        modules = []
        for m in re.finditer(r"^\s*##+\s*模块[一二三四五六七八九十0-9]*[:：]\s*(.+?)\s*$", effective_text, flags=re.MULTILINE):
            name = self.normalize_module_name(m.group(1).strip())
            if name and name not in modules:
                modules.append(name)
        if not modules:
            for m in re.finditer(r"^\s*[-*]\s*模块[:：]\s*(.+?)\s*$", test_points, flags=re.MULTILINE):
                name = self.normalize_module_name(m.group(1).strip())
                if name and name not in modules:
                    modules.append(name)
        return modules

    def missing_modules(self, test_cases_md: str, expected_modules: List[str]) -> List[str]:
        present = set(self.normalize_module_name(c.get("所属模块") or "") for c in self.parse_test_cases_from_markdown(test_cases_md))
        expected = [self.normalize_module_name(m) for m in expected_modules]
        return [m for m in expected if m and m not in present]

    @staticmethod
    def normalize_text_tokens(text: str) -> List[str]:
        if not text:
            return []
        tokens = re.findall(r"[\u4e00-\u9fff]{2,}|[A-Za-z0-9_]{2,}", text)
        stop = {"功能点", "测试点", "有效", "无效", "边界", "正常流", "异常流", "推测"}
        return [t for t in tokens if t not in stop]

    def extract_test_points_by_module(self, test_points_md: str) -> Dict[str, List[str]]:
        summary_match = re.search(r"^\s*#{2,3}\s*模块清单摘要", test_points_md, flags=re.MULTILINE)
        effective_text = test_points_md[:summary_match.start()] if summary_match else test_points_md
        module_points: Dict[str, List[str]] = {}
        current_module = ""
        for line in effective_text.splitlines():
            m = re.match(r"^\s*##+\s*模块[一二三四五六七八九十0-9]*[:：]\s*(.+?)\s*$", line)
            if m:
                current_module = self.normalize_module_name(m.group(1).strip())
                module_points.setdefault(current_module, [])
                continue
            pm = re.match(r"^\s*-\s*\[\s*[xX ]?\s*\]\s*(.+?)\s*$", line)
            if pm and current_module:
                point = pm.group(1).strip()
                if point:
                    module_points[current_module].append(point)
        return module_points

    def build_case_texts_by_module(self, test_cases_md: str) -> Dict[str, List[str]]:
        by_module: Dict[str, List[str]] = {}
        for c in self.parse_test_cases_from_markdown(test_cases_md):
            module = self.normalize_module_name(c.get("所属模块") or "未分类模块")
            text = " ".join([c.get("用例标题", ""), c.get("测试步骤", ""), c.get("预期结果", ""), c.get("测试数据", ""), c.get("重点注意点", "")])
            by_module.setdefault(module, []).append(text)
        return by_module

    def match_point_to_cases(self, point: str, case_texts: List[str]) -> bool:
        point_tokens = self.normalize_text_tokens(point)
        if not point_tokens:
            return True
        need = max(2, int(len(point_tokens) * 0.4))
        for case_text in case_texts:
            case_tokens = set(self.normalize_text_tokens(case_text))
            overlap = sum(1 for t in point_tokens if t in case_tokens)
            if overlap >= need:
                return True
        return False

    def evaluate_point_coverage(self, test_points_md: str, test_cases_md: str) -> Dict[str, object]:
        points_by_module = self.extract_test_points_by_module(test_points_md)
        cases_by_module = self.build_case_texts_by_module(test_cases_md)
        unmatched: Dict[str, List[str]] = {}
        total = 0
        matched = 0
        for module, points in points_by_module.items():
            module_cases = cases_by_module.get(module, [])
            for p in points:
                total += 1
                if self.match_point_to_cases(p, module_cases):
                    matched += 1
                else:
                    unmatched.setdefault(module, []).append(p)
        ratio = (matched / total) if total else 1.0
        return {"total_points": total, "matched_points": matched, "coverage_ratio": ratio, "unmatched_points": unmatched}

    def format_point_coverage_summary(self, coverage: Dict[str, object]) -> str:
        total = int(coverage.get("total_points", 0))
        matched = int(coverage.get("matched_points", 0))
        ratio = float(coverage.get("coverage_ratio", 1.0))
        lines = ["## 测试点覆盖检查（自动）", f"- 测试点总数：{total}", f"- 已匹配测试点：{matched}", f"- 覆盖率：{ratio:.1%}"]
        unmatched = coverage.get("unmatched_points", {}) or {}
        if unmatched:
            lines.append("- 未匹配测试点：")
            for module, points in unmatched.items():
                lines.append(f"  - {module}:")
                for p in points:
                    lines.append(f"    - {p}")
        else:
            lines.append("- 未匹配测试点：无")
        return "\n".join(lines)

    def validate_cases(self, test_points: str, test_cases: str, min_total: int = 0) -> Dict[str, object]:
        expected_modules = self.extract_modules_from_test_points(test_points)
        fixed_cases, stats, _ = self.enforce_summary_consistency(test_cases)
        count_check = stats.get("count_check", {"declared": -1, "actual": 0})
        missing_modules = self.missing_modules(fixed_cases, expected_modules)
        coverage = self.evaluate_point_coverage(test_points, fixed_cases) if test_points else {
            "total_points": 0, "matched_points": 0, "coverage_ratio": 1.0, "unmatched_points": {}
        }
        unmatched_points_count = sum(len(v) for v in (coverage.get("unmatched_points", {}) or {}).values())
        actual_total = int(count_check.get("actual", 0))
        issues = []
        if self.contains_placeholder_text(fixed_cases):
            issues.append("包含占位符文本")
        if missing_modules:
            issues.append(f"缺失模块: {', '.join(missing_modules)}")
        if unmatched_points_count > 0:
            issues.append(f"未覆盖测试点: {unmatched_points_count}")
        if min_total > 0 and actual_total < min_total:
            issues.append(f"用例总数不足: 实际{actual_total} < 期望{min_total}")
        module_summary = (
            f"期望模块数: {len(expected_modules)}\n"
            f"期望模块: {', '.join(expected_modules)}\n"
            f"实际模块数: {len(stats.get('modules', {}))}\n"
            f"实际模块: {', '.join(stats.get('modules', {}).keys())}\n"
            f"缺失模块: {', '.join(missing_modules) if missing_modules else '无'}"
        )
        return {
            "passed": len(issues) == 0,
            "issues": issues,
            "fixed_cases": fixed_cases,
            "stats": stats,
            "count_check": count_check,
            "expected_modules": expected_modules,
            "missing_modules": missing_modules,
            "coverage": coverage,
            "module_summary": module_summary,
            "point_coverage_summary": self.format_point_coverage_summary(coverage),
        }

    @staticmethod
    def estimate_required_new_cases(task_list: str) -> int:
        if not task_list:
            return 0
        m = re.search(r"最小新增用例数[：:]\s*(\d+)\s*\Z", task_list.strip(), flags=re.MULTILINE)
        if not m:
            m = re.search(r"最小新增用例数[：:]\s*(\d+)", task_list)
        if m:
            return max(int(m.group(1)), 0)
        explicit = sum(int(x) for x in re.findall(r"(?:新增|补充)[^\n]{0,20}?(\d+)\s*条", task_list))
        if explicit > 0:
            return explicit
        items = re.findall(r"^\s*[-*]\s*.*(?:新增|补充).*$", task_list, flags=re.MULTILINE)
        if items:
            return len(items)
        numbered = re.findall(r"^\s*\d+[.)、]\s*.*(?:新增|补充).*$", task_list, flags=re.MULTILINE)
        return len(numbered)

    def ensure_case_count_consistency(self, md_content: str) -> Tuple[str, Dict[str, int]]:
        actual = self.count_case_blocks(md_content)
        declared = self.extract_summary_total(md_content)
        fixed = md_content
        if declared != -1 and declared != actual:
            fixed = re.sub(
                r"(\|\s*\*\*?合计\*\*?\s*\|\s*\*\*?\d+\*\*?\s*\|\s*\*\*?\d+\*\*?\s*\|\s*\*\*?\d+\*\*?\s*\|\s*\*\*?)(\d+)(\*\*?\s*\|)",
                rf"\g<1>{actual}\g<3>",
                fixed,
                count=1
            )
        return fixed, {"declared": declared, "actual": actual}
