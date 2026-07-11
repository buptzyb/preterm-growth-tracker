# 早产儿生长追踪报告

根据每日体重、身长、头围和逐顿喂养记录，生成可搜索文字的 A4 PDF 报告。当前模板面向男婴，参照 Fenton 第三代（2025）、WHO 2006 男童标准和中国 WS/T 423-2022。

> 本项目只用于数据整理和辅助沟通，不替代儿科医生的临床判断。

## 快速开始

    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    cp data/child_data.example.json data/child_data.json
    python growth_report.py

输出为 output/growth_report.pdf。

仓库内的脱敏示例报告位于 examples/sample_growth_report.pdf，由 data/child_data.example.json 生成。

## 隐私设计

data/child_data.json 和 output/ 下的生成文件默认被 Git 忽略。公开提交中只有完全虚构的 data/child_data.example.json。请不要使用 git add -f 强行添加真实数据或报告。

喂养记录由 `feeding_config.feed_order` 显式声明字段顺序，前两列固定为小时和母乳量，后面可跟一种或多种配方奶加水量；`feeding_config.formulas` 为每个配方列分别声明名称、热量和冲调体积比。旧三列记录 `[小时, 母乳量, 第一种配方奶加水量]` 会继续兼容，缺少的新增配方列按 0 处理。新增一天时可先复制 `fallback_feeds`；只要数据写入 `feeds` 就按真实记录处理，之后有变动直接更正对应一顿。

## 目录

    parental/
    ├── growth_report.py             # 报告生成入口
    ├── data/
    │   ├── child_data.example.json  # 虚构示例
    │   ├── child_data.json          # 私人数据，Git 忽略
    │   ├── reference/               # 运行所需的派生 LMS 表
    │   └── sources/                 # 原始 PDF/XLSX，Git 忽略
    ├── scripts/                     # LMS 数据提取脚本
    ├── examples/
    │   └── sample_growth_report.pdf # 脱敏示例报告
    ├── output/                      # 私人生成报告，Git 忽略
    └── requirements.txt

## 参考数据

data/reference/ 中的派生 LMS JSON 会提交到仓库，运行报告不需要原始文档。原始 PDF、XLSX 和文本放在 data/sources/，不会进入 Git。重新生成参考数据时可运行 scripts/ 下的提取脚本。

## License

本项目原创代码和文档采用 [MIT License](LICENSE)。Fenton、WHO 和 WS/T 423 相关参考资料及派生数据仍受其各自来源的权利和使用条款约束。
