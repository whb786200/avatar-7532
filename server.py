"""
7532 IMA图书馆服务器
为智能体提供可读写的物料库
"""
import asyncio
import json
import sys
from pathlib import Path

# 设置UTF-8编码
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

from contextlib import asynccontextmanager
from fastapi import FastAPI, UploadFile, File, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

# 路径配置
BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
SKILLS_DIR = BASE_DIR / "skills"
UPLOAD_DIR = BASE_DIR / "uploads"
STATIC_DIR = BASE_DIR / "static"
LOGS_DIR = BASE_DIR / "logs"

# 确保目录存在
for d in [DATA_DIR, SKILLS_DIR, UPLOAD_DIR, STATIC_DIR, LOGS_DIR]:
    d.mkdir(parents=True, exist_ok=True)

# 读取配置
CONFIG_FILE = DATA_DIR / "config.json"
if CONFIG_FILE.exists():
    with open(CONFIG_FILE, encoding='utf-8') as f:
        CONFIG = json.load(f)
else:
    CONFIG = {"project": {"port": 8004, "name": "7532IMA图书馆"}}

PORT = CONFIG.get("project", {}).get("port", 8005)
PROJECT_NAME = CONFIG.get("project", {}).get("name", "7532IMA图书馆")


# ─── 简易内存知识库 ─────────────────────────────────────────────────
class SimpleLibrary:
    def __init__(self):
        self.documents = []
        self.next_id = 1
    
    def add_doc(self, title: str, content: str, tags: list = None):
        doc = {
            "id": self.next_id,
            "title": title,
            "content": content,
            "tags": tags or [],
        }
        self.documents.append(doc)
        self.next_id += 1
        return doc
    
    def search(self, keyword: str):
        keyword = keyword.lower()
        results = []
        for doc in self.documents:
            if keyword in doc["title"].lower() or keyword in doc["content"].lower():
                results.append(doc)
        return results
    
    def get_all(self):
        return self.documents
    
    def delete(self, doc_id: int):
        self.documents = [d for d in self.documents if d["id"] != doc_id]
        return True

library = SimpleLibrary()

# 预添加一些示例文档
library.add_doc(
    "IMA图书馆使用指南",
    "这是一个智能物料库，支持文档上传、标签管理、智能搜索等功能。",
    ["指南", "说明"]
)
library.add_doc(
    "支持的文档格式",
    "PDF、DOC、DOCX、XLS、XLSX、PPT、PPTX、TXT、JPG、PNG、MP4、MP3",
    ["格式", "支持"]
)


# ─── Lifespan ─────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    print(f"[{PROJECT_NAME}] 启动完成，端口: {PORT}")
    yield
    print(f"[{PROJECT_NAME}] 关闭中...")


# ─── FastAPI App ──────────────────────────────────────────────────
app = FastAPI(
    title=PROJECT_NAME,
    version="1.0.0",
    lifespan=lifespan
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 静态文件
if STATIC_DIR.exists():
    STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ─── API 路由 ─────────────────────────────────────────────────────

@app.get("/")
async def root():
    """首页 - 返回静态 index.html"""
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        from fastapi.responses import HTMLResponse
        return HTMLResponse(content=index_file.read_text(encoding="utf-8"))
    return JSONResponse({
        "name": PROJECT_NAME,
        "version": "1.0.0",
        "status": "running",
        "docs_count": len(library.documents),
        "endpoints": {
            "GET /": "本信息",
            "GET /docs": "列出所有文档",
            "POST /docs": "添加文档",
            "GET /docs/{id}": "获取单个文档",
            "DELETE /docs/{id}": "删除文档",
            "GET /search?q=关键词": "搜索文档",
            "POST /upload": "上传文件"
        }
    })

@app.get("/health")
async def health():
    return {"status": "ok"}

@app.get("/docs")
async def list_docs():
    return JSONResponse({
        "count": len(library.documents),
        "documents": library.get_all()
    })

@app.post("/docs")
async def add_doc(request: Request):
    try:
        body = await request.json()
    except Exception:
        body = {}
    title   = body.get("title", "")
    content = body.get("content", "")
    tags    = body.get("tags", [])
    if not title:
        raise HTTPException(status_code=400, detail="title is required")
    if isinstance(tags, str):
        tags = [t.strip() for t in tags.split(",") if t.strip()]
    doc = library.add_doc(title, content, tags)
    return JSONResponse({"success": True, "doc": doc})

@app.get("/docs/{doc_id}")
async def get_doc(doc_id: int):
    for doc in library.documents:
        if doc["id"] == doc_id:
            return JSONResponse(doc)
    raise HTTPException(status_code=404, detail="Document not found")

@app.delete("/docs/{doc_id}")
async def delete_doc(doc_id: int):
    library.delete(doc_id)
    return JSONResponse({"success": True, "deleted_id": doc_id})

@app.get("/search")
async def search(q: str = ""):
    if not q:
        return JSONResponse({"results": [], "query": ""})
    results = library.search(q)
    return JSONResponse({"query": q, "count": len(results), "results": results})

@app.post("/upload")
async def upload_file(file: UploadFile = File(...)):
    # 保存上传文件
    file_path = UPLOAD_DIR / file.filename
    content = await file.read()
    with open(file_path, "wb") as f:
        f.write(content)
    
    # 添加到知识库
    doc = library.add_doc(
        title=file.filename,
        content=f"[文件] {file.filename} ({(len(content)/1024):.1f} KB)",
        tags=["上传文件"]
    )
    
    return JSONResponse({
        "success": True,
        "filename": file.filename,
        "size": len(content),
        "doc_id": doc["id"]
    })


# ─── 启动 ──────────────────────────────────────────────────────────
if __name__ == "__main__":
    print(f"启动 {PROJECT_NAME} on port {PORT}...")
    uvicorn.run(app, host="0.0.0.0", port=PORT, log_level="info")
