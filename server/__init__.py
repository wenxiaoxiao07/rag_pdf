"""前后端分离的 RAG 后端。

分层：
    server/domain      领域模型与端口协议（不依赖 FastAPI/SQLite/rag）
    server/adapters    SQLite 存储、内存队列、RAG 执行器（可替换实现）
    server/services    调度层（命令/状态机）与执行层（worker）
    server/api         FastAPI 接入层（POST 命令 + SSE + 快照）
    server/main        create_app / uvicorn 入口
"""
