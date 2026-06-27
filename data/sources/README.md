# 原始参考资料

此目录用于保存重新生成 LMS 数据时需要的官方 PDF、XLSX 和文本文件。二进制原始资料默认被 Git 忽略。

当前提取脚本约定：

- scripts/extract_wst423_lms.py 读取 data/sources/wst423.txt；
- scripts/extract_peditools_lms.py 在线访问 peditools，并写入 data/reference/。
