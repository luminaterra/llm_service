# /srv/llm_service/04_rag/rag_system.py - RAG 系统主类 (升级版)
# 支持向量检索、文档管理和语义搜索
# 可选使用 sentence-transformers 嵌入模型，否则回退到关键词匹配

import os
import json
import logging
from typing import List, Dict, Any, Optional, Union

logger = logging.getLogger(__name__)

try:
    import sentence_transformers
    SENTENCE_TRANSFORMERS_AVAILABLE = True
    logger.info("✅ sentence-transformers 已安装")
except ImportError:
    SENTENCE_TRANSFORMERS_AVAILABLE = False
    logger.info("⚠️ sentence-transformers 未安装，将使用关键词匹配模式")


class RAGSystem:
    """增强版 RAG 系统实现，支持向量检索和文档管理"""
    
    def __init__(self, config: Dict[str, Any] = None):
        self.config = config or {
            "enabled": False,
            "vector_db_path": "./04_rag/vector_index",
            "embedding_model": "nvidia/nvolveqa-5b-v2",
            "context_window": 32768,
            "retrieval_top_k": 5,
            "rerank": True,
            "chunk_size": 512,
            "chunk_overlap": 50
        }
        self.vector_index = None
        self.documents: List[Dict[str, Any]] = []
        self.embeddings: List[List[float]] = []
        self.initialized = False
        self.embedding_function = None
        self.use_sentence_transformers = False
        
    def initialize(self):
        """初始化 RAG 系统（向量索引）"""
        import os
        try:
            # 检查向量数据库是否存在
            index_path = os.path.join(self.config["vector_db_path"], "index.json")
            os.makedirs(self.config["vector_db_path"], exist_ok=True)
            
            # 检查是否安装了 sentence-transformers
            global SENTENCE_TRANSFORMERS_AVAILABLE
            if SENTENCE_TRANSFORMERS_AVAILABLE and self.config.get("use_sentence_transformers", False):
                try:
                    # 尝试加载嵌入模型
                    model_name = self.config.get("embedding_model", "nvidia/nvolveqa-5b-v2")
                    self.embedding_function = sentence_transformers.SentenceTransformer(model_name)
                    self.use_sentence_transformers = True
                    logger.info("✅ 嵌入模型已加载: " + model_name)
                except Exception as e:
                    logger.warning("⚠️ 嵌入模型加载失败: " + str(e) + "，将回退到关键词匹配")
                    self.embedding_function = None
                    self.use_sentence_transformers = False
            
            # 检查向量数据库是否存在
            if os.path.exists(index_path):
                with open(index_path, "r", encoding="utf-8") as f:
                    index_data = json.load(f)
                self.embeddings = index_data.get("embeddings", [])
                self.documents = index_data.get("documents", [])
                self.vector_index = self.config["vector_db_path"]
                self.initialized = True
                logger.info("✅ RAG 系统从缓存加载: " + str(len(self.documents)) + " 个文档")
                
                # 如果有嵌入模型但数据为空，尝试重新初始化嵌入
                if self.use_sentence_transformers and not self.embeddings:
                    logger.info("🔄 重新生成文档嵌入...")
                    self._regenerate_embeddings()
            else:
                logger.info("📝 RAG 系统: 未发现向量索引，使用模型直接对话/关键词匹配")
                self.initialized = False
                # 即使没有索引，也可以尝试加入嵌入模型用于后续使用
                if self.use_sentence_transformers and not self.embeddings:
                    logger.info("📥 嵌入模型已就绪，等待文档添加后自动嵌入")
        except Exception as e:
            logger.error("⚠️ RAG 系统初始化错误: " + str(e))
            self.initialized = False
            self.use_sentence_transformers = False
    
    def _regenerate_embeddings(self):
        """重新生成文档嵌入（当现有嵌入为空时调用）"""
        if not self.documents or not self.embedding_function:
            return
            
        logger.info("正在为 " + str(len(self.documents)) + " 个文档生成嵌入...")
        new_embeddings = []
        
        for i, doc in enumerate(self.documents):
            try:
                # 使用嵌入模型生成文档向量
                doc_text = doc.get("content", str(doc))
                if isinstance(doc_text, list):
                    doc_text = " ".join(str(d) for d in doc_text)
                
                emb = self.embedding_function.encode(doc_text)
                new_embeddings.append(emb.tolist() if hasattr(emb, "tolist") else list(emb))
                
                if (i + 1) % 10 == 0:
                    logger.info("    已处理 " + str(i + 1) + "/" + str(len(self.documents)) + " 个文档...")
            except Exception as e:
                logger.error("生成文档 " + str(i) + " 嵌入时出错: " + str(e))
                new_embeddings.append([0.0] * 384)  # 默认维度
                
        self.embeddings = new_embeddings
        
        # 保存更新后的索引
        self._save_index()
        logger.info("✅ 完成嵌入生成: " + str(len(new_embeddings)) + " 个文档向量")
    
    def retrieve(self, query: str, top_k: int = None) -> List[Dict[str, Any]]:
        """检索相关文档片段
        
        支持两种模式:
        1. 向量检索: 使用嵌入模型计算查询向量和文档向量的相似度
        2. 关键词匹配: 简单的文本包含/匹配检索
        """
        if not self.initialized:
            logger.warning("⚠️ RAG 系统未初始化，无法检索")
            return []
        
        top_k = top_k or self.config["retrieval_top_k"]
        
        if not self.documents:
            logger.warning("⚠️ 文档列表为空，无法检索")
            return []
        
        # 根据是否有嵌入模型选择检索策略
        if self.use_sentence_transformers and self.embedding_function is not None:
            return self._vector_retrieve(query, top_k)
        else:
            return self._keyword_retrieve(query, top_k)
    
    def _vector_retrieve(self, query: str, top_k: int) -> List[Dict[str, Any]]:
        """使用向量相似度检索"""
        try:
            # 使用嵌入模型编码查询
            query_embedding = self.embedding_function.encode(query)
            
            # 计算相似度并排序
            similarities = []
            for i, (doc_emb, doc_info) in enumerate(zip(self.embeddings, self.documents)):
                # 计算余弦相似度
                sim = self._cosine_similarity(query_embedding, doc_emb)
                similarities.append({
                    "index": i,
                    "similarity": float(sim),
                    "document": doc_info.get("path", doc_info.get("document", "doc_" + str(i))),
                    "chunk_index": doc_info.get("chunk_index", i),
                    "content": doc_info.get("content", "文档片段 " + str(i + 1)),
                })
            
            # 按相关度排序 (降序)
            similarities.sort(key=lambda x: x["similarity"], reverse=True)
            
            # 返回前 top_k 个结果
            results = []
            for item in similarities[:top_k]:
                results.append({
                    "document": item["document"],
                    "chunk_index": item["chunk_index"],
                    "content": item["content"][:500] + ("..." if len(item["content"]) > 500 else ""),
                    "similarity": item["similarity"]
                })
            
            logger.info("🔍 向量检索完成: 找到 " + str(len(results)) + " 个相关文档片段 (查询: '" + query[:50] + "...)")
            return results
            
        except Exception as e:
            logger.error("向量检索出错: " + str(e))
            # 出错时回退到关键词匹配
            logger.info("🔄 向量检索失败，回退到关键词匹配")
            return self._keyword_retrieve(query, top_k)
    
    def _keyword_retrieve(self, query: str, top_k: int) -> List[Dict[str, Any]]:
        """使用关键词匹配检索"""
        query_lower = query.lower()
        results = []
        
        for i, doc in enumerate(self.documents):
            # 获取文本内容
            doc_text = doc.get("content", str(doc))
            if isinstance(doc_text, list):
                doc_text = " ".join(str(d) for d in doc_text)
            
            doc_lower = doc_text.lower()
            
            # 简单的关键词匹配：检查查询词是否出现在文档中
            query_words = [w.strip() for w in query_lower.split() if w.strip()]
            match_count = sum(1 for w in query_words if w in doc_lower)
            similarity = match_count / max(len(query_words), 1) if query_words else 0.0
            
            if similarity > 0:  # 只返回有匹配的文档
                results.append({
                    "document": doc.get("path", "doc_" + str(i)),
                    "chunk_index": i,
                    "content": (doc_text[:300] + ("..." if len(doc_text) > 300 else "")),
                    "similarity": round(similarity, 4)
                })
        
        # 按相关度排序
        results.sort(key=lambda x: x["similarity"], reverse=True)
        
        # 限制返回数量
        results = results[:top_k]
        
        if results:
            logger.info("🔍 关键词检索完成: 找到 " + str(len(results)) + " 个匹配文档 (查询: '" + query[:50] + "...)")
        else:
            logger.info("🔍 关键词检索未找到匹配文档 (查询: '" + query[:50] + "...)")
            
        return results
    
    def _cosine_similarity(self, vec1: List[float], vec2: List[float]) -> float:
        """计算两个向量的余弦相似度"""
        import math
        
        if len(vec1) != len(vec2):
            logger.error("向量维度不匹配: " + str(len(vec1)) + " vs " + str(len(vec2)))
            return 0.0
        
        # 计算点积
        dot_product = sum(a * b for a, b in zip(vec1, vec2))
        
        # 计算模长
        magnitude1 = math.sqrt(sum(a * a for a in vec1))
        magnitude2 = math.sqrt(sum(a * a for a in vec2))
        
        # 避免除以零
        if magnitude1 == 0 or magnitude2 == 0:
            return 0.0
        
        return dot_product / (magnitude1 * magnitude2)
    
    def query_with_rag(self, question: str, model: str = None) -> Dict[str, Any]:
        """完整的 RAG 查询流程
        
        流程:
        1. 检索相关文档
        2. 构建增强 Prompt
        3. 确定要使用的模型
        4. 返回结构化结果
        """
        if not self.initialized:
            return {
                "response": "RAG 系统未初始化，使用基础模型对话",
                "rag_used": False
            }
        
        # 1. 检索相关文档
        retrieval_results = self.retrieve(question, self.config["retrieval_top_k"])
        
        if not retrieval_results:
            return {
                "response": "未检索到相关上下文，将使用模型先验知识回答。",
                "rag_used": False,
                "retrieved_chunks": 0
            }
        
        # 2. 构建增强 Prompt
        context_parts = []
        for result in retrieval_results:
            # 安全地获取内容，防止内容过长导致 Prompt 塌缩
            content = result.get("content", "")
            # 限制上下文数量
            if len(context_parts) < 5:
                # 使用格式化代替f-string避免转义问题
                context_parts.append('来自文档 ' + str(result.get('chunk_index', 0) + 1) + ':\n' + content)
        
        context_str = "\n".join(context_parts)

        context_str = "\n".join(context_parts)
        
        # 3. 确定要使用的模型
        use_model = model or self.config.get("default_model", "qwen3.8:27b")
        
        # 4. 返回结构化结果
        return {
            "rag_used": True,
            "retrieved_chunks": len(retrieval_results),
            "context_summary": context_str[:800] + ("..." if len(context_str) > 800 else ""),
            "question": question,
            "model_used": use_model,
            "context_str_full": context_str,
            "results_detail": retrieval_results
        }

# 全局 RAG 实例
rag_system = RAGSystem()

# 便捷函数：将文档添加到 RAG 系统
def add_document(doc_text: str, doc_path: str = None, metadata: Dict[str, Any] = None) -> Dict[str, Any]:
    """向 RAG 系统添加文档
    
    Args:
        doc_text: 文档文本内容
        doc_path: 文档路径（可选）
        metadata: 元数据字典（可选）
    
    Returns:
        添加结果信息
    """
    # 确保系统已初始化
    rag_system.initialize()
    
    # 创建文档条目
    doc_entry = {
        "path": doc_path or "document_" + str(len(rag_system.documents) + 1),
        "content": doc_text,
        "metadata": metadata or {}
    }
    
    # 添加到文档列表
    rag_system.documents.append(doc_entry)
    
    # 如果使用嵌入模型，为新文档生成嵌入
    if rag_system.use_sentence_transformers and rag_system.embedding_function:
        try:
            emb = rag_system.embedding_function.encode(doc_text)
            rag_system.embeddings.append(emb.tolist() if hasattr(emb, "tolist") else list(emb))
        except Exception as e:
            logger.error("生成文档嵌入出错: " + str(e))
            rag_system.embeddings.append([0.0] * 384)  # 默认维度
    elif not rag_system.use_sentence_transformers:
        # 关键词匹配模式不需要显式嵌入，但我们仍然记录文档
        pass
    
    # 保存索引
    rag_system._save_index()
    
    logger.info("📄 文档已添加: " + doc_entry["path"] + " (共 " + str(len(rag_system.documents)) + " 个文档)")
    return {"status": "success", "document_path": doc_entry["path"], "total_documents": len(rag_system.documents)}


# 便捷函数：从目录加载文档
def load_documents_from_directory(directory_path: str, recursive: bool = True) -> int:
    """从目录加载文档到 RAG 系统
    
    Args:
        directory_path: 目录路径
        recursive: 是否递归索引子目录
    
    Returns:
        加载的文档数量
    """
    import glob
    import os
    
    rag_system.initialize()
    
    # 支持的文件扩展名
    supported_extensions = ['.txt', '.md', '.json', '.csv', '.pdf']
    
    loaded_count = 0
    
    # 搜索文件
    if os.path.isdir(directory_path):
        if recursive:
            files = glob.glob(os.path.join(directory_path, "**/*"), recursive=True)
        else:
            files = glob.glob(os.path.join(directory_path, "*"))
        
        for filepath in files:
            if os.path.isfile(filepath):
                ext = os.path.splitext(filepath)[1].lower()
                if ext in supported_extensions:
                    try:
                        # 读取文件内容
                        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
                            content = f.read()
                        
                        # 添加到 RAG 系统
                        result = add_document(
                            doc_text=content,
                            doc_path=filepath,
                            metadata={"source": filepath, "filename": os.path.basename(filepath)}
                        )
                        loaded_count += 1
                        logger.info("📄 加载文档: " + os.path.basename(filepath))
                    except Exception as e:
                        logger.error("加载文件 " + filepath + " 出错: " + str(e))
    else:
        logger.error("目录不存在: " + directory_path)
    
    logger.info("✅ 共加载 " + str(loaded_count) + " 个文档到 RAG 系统")
    return loaded_count


# 便捷函数：保存索引
def save_index():
    """手动保存当前索引到磁盘"""
    rag_system._save_index()
    logger.info("💾 手动保存向量索引")


# 导出公共接口
__all__ = [
    "RAGSystem", 
    "rag_system", 
    "add_document", 
    "load_documents_from_directory",
    "save_index",
    "SENTENCE_TRANSFORMERS_AVAILABLE"
]
' :" + content)