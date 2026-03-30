#!/usr/bin/env python3
"""
已评审版本导出脚本 - 将初版Markdown转换为Excel/Word格式

使用方法:
    python export_optimized_files.py --auto
    python export_optimized_files.py --source_dir "outputs/20260326_创作灵感需求PRD"
    python export_optimized_files.py --source_dir "outputs/20260326_创作灵感需求PRD" --target_dir "outputs/20260326_创作灵感需求PRD/已评审"
    python export_optimized_files.py --auto --full_workflow  # 运行完整评审工作流
"""
import sys
from pathlib import Path
from datetime import datetime

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent))

from testcase_generator import Config, TestCaseGenerator
from testcase_exporter import TestCaseExporter
import argparse


def find_latest_output_dir():
    """查找最新的输出目录"""
    output_dirs = [d for d in Config.OUTPUTS_DIR.iterdir() if d.is_dir()]
    if not output_dirs:
        return None

    # 按修改时间排序，返回最新的
    output_dirs.sort(key=lambda x: x.stat().st_mtime, reverse=True)
    return output_dirs[0]


def main():
    """主入口"""
    parser = argparse.ArgumentParser(description="已评审版本导出工具")
    parser.add_argument("-s", "--source_dir", help="初版输出目录路径")
    parser.add_argument("-t", "--target_dir", help="已评审版本输出目录路径（可选，默认在源目录下的'已评审'文件夹）")
    parser.add_argument("-a", "--auto", action="store_true", help="自动查找最新的输出目录并导出")
    parser.add_argument("-f", "--full_workflow", action="store_true", help="运行完整的评审工作流（包括任务清单、修改、补充用例）")

    args = parser.parse_args()

    # 确定源目录
    source_dir = None
    if args.auto:
        source_dir = find_latest_output_dir()
        if not source_dir:
            print("❌ 未找到输出目录")
            return
        print(f"✅ 自动找到最新输出目录: {source_dir}")
    elif args.source_dir:
        source_dir = Path(args.source_dir)
        if not source_dir.is_absolute():
            source_dir = Config.BASE_DIR / args.source_dir
        if not source_dir.exists() or not source_dir.is_dir():
            print(f"❌ 源目录不存在: {source_dir}")
            return
    else:
        print("使用方式:")
        print("  自动模式: python export_optimized_files.py --auto")
        print("  指定目录: python export_optimized_files.py --source_dir <目录路径>")
        print("  指定目标: python export_optimized_files.py --source_dir <源目录> --target_dir <目标目录>")
        print("  完整工作流: python export_optimized_files.py --auto --full_workflow")
        return

    # 如果使用完整工作流
    if args.full_workflow:
        print("\n" + "=" * 60)
        print("运行完整评审工作流")
        print("=" * 60)

        # 获取产品名称
        product_name = "未命名产品"
        metadata_file = source_dir / "metadata.json"
        if metadata_file.exists():
            import json
            metadata = json.loads(metadata_file.read_text(encoding="utf-8"))
            product_name = metadata.get("product_name", product_name)

        generator = TestCaseGenerator(output_name=product_name, clean_existing=False)
        # 修改输出目录到源目录
        generator.output_dir = source_dir
        generator.timestamp = datetime.now().strftime("%Y%m%d")
        results = generator.run_review_pipeline(source_dir)
        if results and results.get("quality_gate") and "门禁状态：未通过" in results["quality_gate"]:
            print("⚠️  评审工作流已执行，质量门禁未通过，但继续导出已评审格式文件。")
        # full_workflow 内部已完成已评审导出，这里直接结束，避免重复导出污染目录
        return

    # 确定目标目录
    target_dir = None
    if args.target_dir:
        target_dir = Path(args.target_dir)
        if not target_dir.is_absolute():
            target_dir = Config.BASE_DIR / args.target_dir
    else:
        target_dir = source_dir / "已评审"

    # 从源目录的metadata.json读取产品名称
    product_name = "未命名产品"
    metadata_file = source_dir / "metadata.json"
    if metadata_file.exists():
        try:
            import json
            metadata = json.loads(metadata_file.read_text(encoding="utf-8"))
            product_name = metadata.get("product_name", product_name)
        except Exception as e:
            print(f"⚠️  读取元数据失败: {e}")

    print(f"📦 产品名称: {product_name}")
    print(f"📂 源目录: {source_dir}")
    print(f"📂 目标目录: {target_dir}")

    # 执行导出
    exporter = TestCaseExporter(source_dir, target_dir)
    exporter.export_all(product_name)


if __name__ == "__main__":
    main()
