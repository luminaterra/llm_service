# /srv/llm_service/04_rag/vector_index/ - 向量索引存储目录
# 该目录存储向量数据库文件
# index.json 格式示例:
# {
#   "embeddings": [[0.1, 0.2, ...], [0.3, 0.4, ...]],  # 向量列表
#   "documents": ["doc1_path", "doc2_path"]  # 对应的文档路径列表
# }

# 空的 index.json 模板:
import json
index_data = {"embeddings": [], "documents": []}
with open("index.json", "w", encoding="utf-8") as f:
    json.dump(index_data, f, ensure_ascii=False, indent=2)
