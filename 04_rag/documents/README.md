# /srv/llm_service/04_rag/documents/ - 文档库目录
# 该目录存储待检索的文档片段
# 推荐结构:
# documents/
#   ├── chapter1.txt
#   ├── chapter2.txt
#   ├── technical_specs.md
#   └── faq.md

# 每个文档应包含：
# - 清晰的标题和章节标记
# - 结构化的技术内容
# - 便于分块的合理段落长度

# 文档分块配置 (config.py 中的 chunk_size/chunk_overlap 控制):
# - 典型块大小: 512 字符或Token
# - 重叠量: 50 字符确保上下文连续性
# - 自动分块将在RAG系统初始化时进行
