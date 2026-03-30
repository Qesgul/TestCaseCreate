#!/usr/bin/env python3
"""
简易运行脚本 - 一键运行测试用例生成器

使用方法：
    1. 将需求文档放入 inputs/ 目录
    2. 双击运行此脚本，或在命令行执行：python easy_run.py
"""
import sys
from pathlib import Path

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent))

from testcase_generator import run_from_inputs

if __name__ == "__main__":
    print("=" * 60)
    print("测试用例生成器 - 一键运行")
    print("=" * 60)
    print()

    try:
        result = run_from_inputs()
        print()
        print("=" * 60)
        print("任务完成！")
        print("=" * 60)
        if result and result.get("output_dir"):
            print(f"生成的文件已保存到: {result['output_dir']}")
        else:
            print("未生成输出（请确认 inputs 目录下有需要处理的文档）。")
    except KeyboardInterrupt:
        print("\n任务被用户中断")
        sys.exit(1)
    except Exception as e:
        print(f"\n错误: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
