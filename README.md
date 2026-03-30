# 测试用例生成器

## 1. 项目定位

测试用例生成器是一个基于 LLM 的提示词驱动项目，用于将产品需求文档自动转换为结构化测试资产。  
项目核心目标是：提升测试分析与用例设计效率，形成"可评审、可追踪、可导出"的标准化产物。

## 2. 核心能力

- 提示词驱动的多环节 Agent 流程：需求分析 -> 测试点生成 -> 用例撰写 -> 用例评审 -> 测试报告
- 支持多输入方式：文件输入与直接文本输入
- 支持多文档格式：`.md`、`.txt`、`.pdf`、`.docx`、`.xlsx`
- 内置测试设计方法：等价类划分、边界值分析、场景法、错误推测
- 输出结构化且按时间归档，便于版本管理和复盘
- 增加高风险控制步骤：需求澄清关口、追溯矩阵、质量门禁
- 增加中风险控制步骤：去重与冲突检测、LLM可重复性元数据记录
- 提示词精简：以"主链路 + 单兜底修复"替代多轮补丁链路，减少调用与分叉
- 提示词格式契约：每个提示词明确输出格式的正例/反例，确保 LLM 输出可被代码正则解析

## 3. 工作流演进（当前方案）

项目已从"生成即导出"升级为"先评审、后导出"的四阶段流程：

### 阶段A：初版生成（V1）

- 仅输出 Markdown 文件，便于快速审阅和修改
- 典型输出：
  - `01_requirement_analysis.md`
  - `02_test_points.md`
  - `03_test_cases.md`
  - `04_case_review.md`
  - `05_test_report.md`
  - `metadata.json`

### 阶段B：用例评审

在该阶段只输出评审意见，作为后续修改输入：

- 输出 `04_case_review.md`
- 评审中包含模块一致性、覆盖一致性维度，并接收完整测试点文档用于对照检查
- 为后续"修改+补充+修复"提供结构化依据

### 阶段C：用例修改（V2）

该阶段将"任务规划、用例修改、用例补充、统一修复"统一收敛为一个提示词 `prompts/manage_case_changes.md`，但代码层面保留独立步骤方法，支持单独调用。代码按 mode 裁剪上下文，只传入当前模式所需的字段，避免 Token 浪费。

- 先生成修改任务清单（`06_task_list.md`）
- 再生成补充任务清单（`08_supplement_task_list.md`）
- 统一执行修改与补充，产出 `07_modified_test_cases.md`
- 如校验失败，触发同一提示词下的 `repair` 模式进行单次兜底修复
- 完成后执行去重/冲突清洗、追溯矩阵、质量门禁、V2报告（均为内部步骤）
- 全程统一执行数量一致性与模块覆盖校验

### 阶段D：输出最终用例

- 在初版目录下生成 `已评审/` 子目录
- 统一沉淀最终版本文件并导出：
  - `产品名称_测试用例_已评审.xlsx`
  - `产品名称_测试用例_已评审.csv`
  - `产品名称_测试报告_已评审.docx`
- 质量门禁结果只做风险提示，不阻断最终结果导出（门禁状态会写入最终报告与元数据）

## 4. 目录与产物组织

输出目录采用"同源目录分层管理"：

- 初版文件与已评审文件位于同一需求目录下
- 通过 `已评审/` 子目录隔离最终发布版
- 便于横向对比 V1 与 V2，符合测试评审过程管理习惯

示例结构（中间文件 + 最终物）：

```text
outputs/YYYYMMDD_需求名称/
├── 01_requirement_analysis.md
├── 02_test_points.md
├── 03_test_cases.md
├── 04_case_review.md
├── 05_test_report.md
├── 06_task_list.md
├── 07_modified_test_cases.md
├── 08_supplement_task_list.md
├── 10_dedup_conflict_report.md
├── 11_traceability_v2.md
├── 12_quality_gate.md
├── metadata.json
└── 已评审/
    ├── 03_test_cases.md
    ├── 05_test_report.md
    ├── metadata.json
    ├── 产品名称_测试用例_已评审.xlsx
    ├── 产品名称_测试用例_已评审.csv
    └── 产品名称_测试报告_已评审.docx
```

说明：评审修改阶段会先生成 `06_task_list.md` 与 `08_supplement_task_list.md`，再统一执行"修改+补充"，最终仅以 `07_modified_test_cases.md` 作为评审后主用例文档。

说明：`05_test_report.md`（以及导出的 `docx` 测试报告）会在"需求分析（摘要）"区域中自动整合对应内容：V1 包含需求澄清与追溯矩阵摘要；V2 会详细保留追溯矩阵内容，并汇总质量门禁、任务清单、去重冲突检测等信息到最终报告（`已评审/05_test_report.md`）。

说明：输出目录命名为 `YYYYMMDD_需求名称`，不包含额外时间戳。

## 5. 主要脚本与职责

- `testcase_generator.py`：核心生成器，负责从输入到初版与评审链路（含工作流方法）
- `case_quality_service.py`：用例质量子模块，独立承载数量一致性、模块一致性、覆盖率与修复前校验逻辑
- `testcase_exporter.py`：导出子模块，独立承载 Markdown -> Excel/CSV/Word 导出（解析逻辑委托给 `CaseQualityService`）
- `export_optimized_files.py`：导出与流程编排脚本，支持自动定位目录和完整工作流参数
- `easy_run.py`：一键启动入口（便于快速落地）
- `prompts/`：各环节提示词模板，支持按团队规范定制
  - 当前采用精简模板集：分析、测试点、用例生成、评审、统一变更（规划/修改补充/修复）、追溯矩阵、报告
  - 项目仍以提示词驱动：业务动作由提示词定义，代码层负责编排、校验与确定性兜底
  - 主流程已进一步瘦身：`testcase_generator.py` 直接调用 `CaseQualityService`，减少同名透传方法
  - 质量门禁改为代码内确定性规则计算（不再依赖单独提示词），覆盖率优先使用代码计算结果
  - 去重与冲突检测已改为代码内确定性实现（不再依赖单独提示词）

### 提示词-流程映射（7个提示词，10个流程映射项）

| 流程阶段 | 提示词文件 | 作用说明 |
|------|------|------|
| 需求分析 | `analyze_requirements.md` | 产出模块拆解（固定 `#### 模块X：名称` 格式）、流程、风险与"需求澄清/冻结建议" |
| 测试点生成 | `generate_test_points.md` | 基于需求分析产出结构化测试点（`### 模块X：` + `- [ ]` 格式） |
| 初版用例生成 | `generate_test_cases.md` | 按模块生成可执行测试用例，注入模块清单约束，输出含格式正反例 |
| 用例评审 | `review_test_cases.md` | 接收用例 + 测试点，评审完整性/有效性/覆盖性 |
| 变更任务规划（修改） | `manage_case_changes.md`（`mode=plan_modify`） | 从评审结果生成修改类任务清单 |
| 变更任务规划（补充） | `manage_case_changes.md`（`mode=plan_supplement`） | 生成补充任务，末行固定输出 `最小新增用例数：N` |
| 执行修改与补充 | `manage_case_changes.md`（`mode=apply_all`） | 按任务清单一次性执行修改与新增补充，输出格式与初版一致 |
| 统一修复（单兜底） | `manage_case_changes.md`（`mode=repair`） | 校验不通过时一次性修复模块/覆盖/数量问题 |
| 报告生成 | `generate_test_report.md` | 汇总分析、评审、追溯、门禁结论生成测试报告 |
| 追溯矩阵 | `build_traceability_matrix.md` | 生成需求-测试点-用例追溯矩阵，覆盖率格式固定为 `XX.X%` |

说明：去重冲突检测与质量门禁不再依赖提示词，已由代码内确定性逻辑实现，减少模型调用并提高稳定性。

### 提示词格式契约设计原则

每个提示词的输出格式与代码解析正则之间建立"格式契约"：

1. **正例约束**：提示词中给出唯一允许的输出格式示例
2. **反例禁止**：列出常见的错误格式变体并标注 ✗
3. **分隔规范**：表格间空行、模块间分隔线等结构约束
4. **字段值规范**：如 `所属模块` 只填名称不带前缀、`预计执行时间` 必须为 `N分钟`

### 命名与调用约定（当前）

- 主流程方法统一使用 `run_*_pipeline`：`run_generation_pipeline`、`run_review_pipeline`
- 保留兼容入口：`run(...)`、`run_review_workflow(...)`（内部转发到新命名）
- 提示词文件统一使用 `动词_对象` 命名：如 `analyze_requirements.md`、`generate_test_cases.md`
- 统一变更提示词使用 `manage_case_changes.md`，通过 `mode` 区分规划/执行/修复；代码按 mode 裁剪上下文
- 输出目录命名固定为 `YYYYMMDD_需求名称`

## 6. 使用方式（推荐）

### 常规两步

1) 生成初版：

```bash
python easy_run.py
```

2) 评审后导出（可启用完整工作流）：

```bash
python export_optimized_files.py --auto --full_workflow
```

`--full_workflow` 会在内部完成已评审导出，不会再执行二次导出，避免已评审目录出现非最终文件。
并且会在最终报告中写入"最终用例统计（自动校验）"，确保报告数量与最终测试用例数量一致。
评审阶段单次 `apply_all` 后会对初版用例按 ID 自动回填遗漏块；若补充任务要求的新增条数过大，默认仅将「最小新增用例数」截断到 `MAX_SUPPLEMENT_NEW_CASES_PER_CALL`（默认 60，设为 `0` 表示不截断）。

### 分步单独调用（代码级）

为便于流程编排与二次集成，评审修改链路已拆分为可单独调用的方法（底层统一走 `prompts/manage_case_changes.md`）：

- 生成修改任务：`_plan_modify_tasks(...)`
- 生成补充任务：`_plan_supplement_tasks(...)`
- 执行修改+补充：`_apply_review_changes(...)`
- 统一修复兜底：`_repair_test_cases_once(...)`
- 初版主流程：`run_generation_pipeline(...)`
- 评审主流程：`run_review_pipeline(...)`

最小调用示例：

```python
from pathlib import Path
from testcase_generator import TestCaseGenerator

# 1) 初版生成
product_name = "示例需求"
product_doc = Path("inputs/example.md").read_text(encoding="utf-8")

generator = TestCaseGenerator(output_name=product_name, clean_existing=True)
v1_results = generator.run_generation_pipeline(product_doc, product_name)
source_dir = Path(v1_results["output_dir"])

# 2) 评审与最终导出（基于 V1 目录）
review_results = generator.run_review_pipeline(source_dir)
print("评审输出目录:", source_dir / "已评审")
print("质量门禁是否通过:", review_results.get("quality_gate_passed"))
```

### 指定目录模式

```bash
python testcase_generator.py --auto
python export_optimized_files.py --source_dir "outputs/日期_需求名称" --full_workflow
```

## 7. 版本状态定义

- V1.0：初版 - 等待评审（以 Markdown 产物为主）
- V2.0：已评审优化（完成修改/补充并输出最终格式文件）

版本状态通过 `metadata.json` 进行标记，确保流程状态可追踪。

## 8. 质量门禁与可重复性

- 质量门禁信息：汇总在最终报告（`已评审/05_test_report.md`）中，同时写入 `已评审/metadata.json` 的门禁状态字段
- 门禁覆盖率优先使用代码确定性计算（`CaseQualityService.evaluate_point_coverage`），仅在无代码结果时回退到 LLM 自报值
- 门禁高风险项仅匹配"未解决/待确认/待处理"状态标记，不误匹配 P0 优先级等关键词
- 默认门禁规则：
  - 高风险待处理项 = 0
  - 重复用例ID数 = 0
  - 冲突用例数 = 0
  - 追溯覆盖率 >= 95%
- 可重复性信息写入 `metadata.json`：
  - LLM 模型、温度、max_tokens
  - 输入文档哈希
  - 全部提示词模板哈希

## 9. 本轮优化成果总结

根据现有文档归并，项目已完成以下关键优化：

- 流程重构：实现"初版仅 Markdown、评审后再导出"
- 新增需求澄清关口：降低歧义需求直接进入设计的风险
- 新增追溯矩阵：补齐需求到用例的覆盖闭环
- 新增质量门禁：导出前自动校验准出条件（覆盖率优先使用代码计算）
- 导出能力解耦：导出逻辑从主生成流程中分离，解析逻辑统一委托 `CaseQualityService`
- 工作流升级：新增任务清单、修改、补充、V2报告的闭环步骤
- 新增去重与冲突检测：减少冗余与冲突用例
- 新增可重复性元数据：保证同输入下结果可追踪
- 目录规范化：已评审产物统一放在初版目录下的 `已评审/`
- 代码与文档清理：移除临时脚本与冗余内容，文档结构更统一
- 提示词格式契约：每个提示词增加正例/反例/分隔约束，确保输出可被代码可靠解析
- 上下文裁剪：`manage_case_changes` 按 mode 只传入所需字段，减少 Token 浪费
- 占位符检测修复：中文环境下正确使用 lookaround 替代 `\b`，避免误报
- 去重正则修复：`_deduplicate_and_check_conflicts` 中正则使用 `$` + `re.MULTILINE` 导致惰性量词在每行末尾即终止匹配，用例块被截断为 1-2 行，改用 `\Z`（字符串末尾）修复
- 测试点提取一致性：`extract_test_points_by_module` 与 `extract_modules_from_test_points` 统一排除"模块清单摘要"段落，避免摘要内容干扰覆盖率计算
- 死代码清理：移除 `testcase_exporter.py` 中已废弃的 `_markdown_table_to_csv` 方法
- 测试点按模块名聚合：`_extract_module_sections_from_test_points` 对同名模块多段合并，避免 `section_dict` 后写覆盖前写导致缺模块/补充失败
- 汇总表剥离逻辑：`strip_all_summary_sections` 仅按连续 `|` 表行移除「测试用例汇总」块，**不再**用 `\n---\n` 作为结束标记（与用例块间 `---` 冲突，会导致 `enforce_summary_consistency` / V2 ID 合并后丢失用例）；历史上曾用 `$`/`\Z` 前瞻仍易与正文 `---` 误配
- V2 用例 ID 回填：`apply_all` 后与初版按 `TC-` ID 合并，新版优先，初版有而新版无的块自动追加，减轻截断导致的用例数回退
- 单次补充上限：环境变量 `MAX_SUPPLEMENT_NEW_CASES_PER_CALL`（默认 `60`）限制传给模型的「最小新增用例数」，过大时由 `repair`/后续运行继续补齐
- 提示词：`generate_test_points` 禁止重复同级模块标题；`generate_test_cases` 区分全量/单模块分批自检范围

## 10. 项目价值

- 提升测试设计效率与一致性
- 降低从需求到可执行用例的转换成本
- 通过分步评审机制提高用例质量
- 支持团队在不同阶段输出不同粒度成果（分析稿/执行稿）
