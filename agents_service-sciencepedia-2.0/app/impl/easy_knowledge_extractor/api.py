import os
import sys
import yaml
import re
from pathlib import Path
from typing import Optional, Dict, Any
from datetime import datetime

from fastapi import FastAPI, File, UploadFile, HTTPException, Body
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import shutil

# Add project path
_p = Path(__file__).resolve()
for _dir in [_p.parent, *_p.parents]:
    if (_dir / "src").exists() and str(_dir) not in sys.path:
        sys.path.insert(0, str(_dir))
        break

from dotenv import load_dotenv
load_dotenv()

from src import (
    AzureOpenAIClient,
    MathpixParser,
    setup_logger,
)

from pipelines.basic_pipeline import Basic_Pipeline


# ==================== Configuration ====================

def load_config(config_path: str = "config/config.yaml") -> Dict[str, Any]:
    """Load configuration from YAML file"""
    if not os.path.exists(config_path):
        raise FileNotFoundError(f"Configuration file not found: {config_path}")
    
    with open(config_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Replace environment variables
    pattern = re.compile(r'\$\{([^}]+)\}')
    content = pattern.sub(lambda m: os.environ.get(m.group(1), m.group(0)), content)
    
    return yaml.safe_load(content)


# ==================== Data Models ====================

class ConfigOverride(BaseModel):
    """Configuration override options"""
    chunker_type: Optional[str] = Field(None, description="Chunker type: simple/llm")
    chunk_size: Optional[int] = Field(None, ge=100, le=10000, description="Chunk size")
    overlap: Optional[int] = Field(None, ge=0, le=2000, description="Overlap size")
    extract_xml: Optional[bool] = Field(None, description="Whether to extract XML knowledge")
    extract_topics: Optional[bool] = Field(None, description="Whether to extract topics")
    max_topics: Optional[int] = Field(None, ge=1, le=50, description="Maximum number of topics")
    max_workers: Optional[int] = Field(None, ge=1, le=32, description="Number of concurrent workers")


class ProcessRequest(BaseModel):
    """Document processing request"""
    config_override: Optional[ConfigOverride] = None


class ProcessResponse(BaseModel):
    """Document processing response"""
    status: str
    chunks_count: Optional[int] = None
    file_type: Optional[str] = None
    output_dir: Optional[str] = None
    has_xml: Optional[bool] = None
    has_topics: Optional[bool] = None
    error: Optional[str] = None
    processing_time: Optional[float] = None


# ==================== FastAPI Application ====================

app = FastAPI(
    title="Easy Knowledge Extractor",
    description="Easy document knowledge extraction service - 支持PDF/Markdown解析、分块和知识提取",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global config and logger
base_config = load_config("config/config.yaml")
logger = setup_logger('EasyKnowledgeExtractor', log_file='logs/api.log')

# Ensure directories exist
Path("logs").mkdir(exist_ok=True)
Path("uploads").mkdir(exist_ok=True)
Path("outputs").mkdir(exist_ok=True)


# ==================== Helper Functions ====================
def sanitize_filename(filename: str) -> str:
    """清理文件名，防止路径遍历"""
    clean = re.sub(r'[^\w\s.-]', '', filename)
    clean = re.sub(r'[/\\]', '', clean)
    return clean[:100]

def merge_config(base_config: Dict, override: Optional[ConfigOverride]) -> Dict:
    """Merge base config with override"""
    import copy
    config = copy.deepcopy(base_config)
    
    if override:
        # Override chunker config
        if override.chunker_type is not None:
            config['chunker']['type'] = override.chunker_type
        if override.chunk_size is not None:
            config['chunker']['chunk_size'] = override.chunk_size
        if override.overlap is not None:
            config['chunker']['overlap'] = override.overlap
        
        # Override extractor config
        if override.extract_xml is not None:
            config['extractor']['extract_xml'] = override.extract_xml
        if override.extract_topics is not None:
            config['extractor']['extract_topics'] = override.extract_topics
        if override.max_topics is not None:
            config['extractor']['max_topics'] = override.max_topics
        if override.max_workers is not None:
            config['extractor']['max_workers'] = override.max_workers
    
    return config


def process_document(file_path: str, doc_name: str, config: Dict) -> Dict:
    """Process a single document"""
    try:
        # Initialize PDF parser if needed
        pdf_parser = None
        file_ext = Path(file_path).suffix.lower()
        
        if file_ext == '.pdf':
            mathpix_api_id = config['parser']['mathpix_api_id']
            mathpix_api_key = config['parser']['mathpix_api_key']
            if not mathpix_api_id or not mathpix_api_key:
                raise ValueError("PDF processing requires Mathpix API configuration")
            
            pdf_parser = MathpixParser(api_id=mathpix_api_id, api_key=mathpix_api_key)
        
        # Create and run pipeline
        pipeline = Basic_Pipeline(config, pdf_parser=pdf_parser)
        result = pipeline.process_document(file_path, doc_name=doc_name)
        
        return result
    
    except Exception as e:
        logger.error(f"Processing error: {str(e)}", exc_info=True)
        raise


# ==================== API Endpoints ====================

@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "service": "Easy Knowledge Extractor",
        "version": "1.0.0 (Synchronous)",
        "mode": "同步处理模式 - 支持长时间任务",
        "config": {
            "llm_model": base_config['llm']['model_name'],
            "chunker_type": base_config['chunker']['type'],
            "extract_xml": base_config['extractor']['extract_xml'],
            "extract_topics": base_config['extractor']['extract_topics']
        },
        "endpoints": {
            "process": "POST /api/process - 同步处理（可能需要30分钟）",
            "download": "GET /api/download/{doc_name}/{file_type}",
            "config": "GET /api/config"
        },
        "note": "⚠️  处理期间会阻塞此请求，其他请求需等待。请确保客户端超时设置足够长。"
    }



@app.get("/api/config")
async def get_config():
    """Get current configuration"""
    config = base_config.copy()
    
    # Hide sensitive information
    if 'api_key' in config.get('llm', {}):
        config['llm']['api_key'] = '***' if config['llm']['api_key'] else None
    if 'mathpix_api_id' in config.get('parser', {}):
        config['parser']['mathpix_api_id'] = '***' if config['parser']['mathpix_api_id'] else None
    if 'mathpix_api_key' in config.get('parser', {}):
        config['parser']['mathpix_api_key'] = '***' if config['parser']['mathpix_api_key'] else None
    
    return config

@app.get("/api/debug/{doc_name}")
async def debug_files(doc_name: str):
    """Debug endpoint to check file structure"""
    output_dir = Path("outputs") / doc_name
    
    result = {
        "doc_name": doc_name,
        "output_dir": str(output_dir),
        "output_dir_absolute": str(output_dir.resolve()),
        "exists": output_dir.exists(),
        "files": []
    }
    
    if output_dir.exists():
        for item in sorted(output_dir.rglob("*")):
            if item.is_file():
                result["files"].append({
                    "path": str(item.relative_to(output_dir)),
                    "absolute": str(item.resolve()),
                    "size": item.stat().st_size,
                    "exists": item.exists()
                })
    
    # 检查下载映射
    file_map = {
        "chunks": output_dir / "chunks.json",
        "xml": output_dir / "extraction_result" / "structured_analysis.xml",
        "topics": output_dir / "extraction_result" / "all_topics.json",
        "markdown": output_dir / f"{doc_name}.md"
    }
    
    result["file_map"] = {}
    for file_type, file_path in file_map.items():
        result["file_map"][file_type] = {
            "path": str(file_path),
            "exists": file_path.exists()
        }
    
    return result


@app.post("/api/process", response_model=ProcessResponse)
async def process_file(
    file: UploadFile = File(..., description="PDF or Markdown file"),
    config_override: Optional[str] = Body(None, description="Configuration override (JSON string)")
):
    """Process a document (synchronous)"""
    
    import uuid
    import time
    
    # ⭐ 第一步：初始化所有变量
    override = None
    temp_dir = None
    
    try:
        # ⭐ 第二步：验证文件类型
        file_ext = Path(file.filename).suffix.lower()
        if file_ext not in ['.pdf', '.md', '.markdown', '.txt']:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file format: {file_ext}. Supported: .pdf, .md, .markdown, .txt"
            )
        
        # ⭐ 第三步：解析 config_override
        if config_override:
            try:
                import json
                override_dict = json.loads(config_override)
                override = ConfigOverride(**override_dict)
            except Exception as e:
                raise HTTPException(status_code=400, detail=f"Invalid config override: {str(e)}")
        
        # ⭐ 第四步：生成文档名
        doc_name = f"{Path(file.filename).stem}_{uuid.uuid4().hex[:8]}"
        
        # ⭐ 第五步：保存上传的文件
        temp_dir = Path("uploads") / doc_name
        temp_dir.mkdir(exist_ok=True, parents=True)
        file_path = temp_dir / file.filename
        
        with open(file_path, "wb") as buffer:
            content = await file.read()
            buffer.write(content)
        
        logger.info(f"📤 Processing: {file.filename} ({len(content)/1024/1024:.2f} MB)")
        
        # ⭐ 第六步：合并配置（现在 override 已经定义了）
        config = merge_config(base_config, override)
        
        # Set output directory
        output_dir = Path("outputs") / doc_name
        config['output_dir'] = str(output_dir)
        
        logger.info(f"📁 Output directory: {output_dir}")
        
        # Start timing
        start_time = time.time()
        
        # Process document
        result = process_document(str(file_path), doc_name, config)
        
        # End timing
        processing_time = time.time() - start_time
        
        logger.info(f"✅ Processing completed in {processing_time:.1f}s")
        
        # Log actual output
        actual_output_dir = Path(result.get('output_dir', config['output_dir']))
        logger.info(f"📂 Actual output: {actual_output_dir}")
        
        if actual_output_dir.exists():
            file_list = list(actual_output_dir.rglob("*"))
            logger.info(f"📄 Generated {len([f for f in file_list if f.is_file()])} files")
            for f in file_list:
                if f.is_file():
                    logger.info(f"   - {f.relative_to(actual_output_dir)} ({f.stat().st_size} bytes)")
        else:
            logger.error(f"❌ Output directory not found: {actual_output_dir}")
        
        # Cleanup uploaded file
        if temp_dir and temp_dir.exists():
            shutil.rmtree(temp_dir)
        
        if result['status'] == 'success':
            # ⭐ 修改：实际文件在双层目录下
            actual_output_dir = output_dir / doc_name  # 添加一层
    
            # Check for generated files
            has_xml = (actual_output_dir / "extraction_result" / "structured_analysis.xml").exists()
            has_topics = (actual_output_dir / "extraction_result" / "all_topics.json").exists()
            
            return ProcessResponse(
                status='success',
                chunks_count=result.get('chunks_count', 0),
                file_type=result.get('file_type', 'unknown'),
                output_dir=str(output_dir),
                has_xml=has_xml,
                has_topics=has_topics,
                processing_time=processing_time
            )
        else:
            raise HTTPException(status_code=500, detail=result.get('error', 'Processing failed'))
    
    except HTTPException:
        raise
    except Exception as e:
        # Cleanup on error
        if temp_dir and temp_dir.exists():
            shutil.rmtree(temp_dir)
        logger.error(f"❌ Error: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/process-async")
async def process_file_async(
    file: UploadFile = File(...),
    config_override: Optional[str] = Body(None)
):
    """
    Process a document (placeholder for async processing)
    
    This endpoint should integrate with your external queue system:
    - Celery: celery_app.send_task('process_document', args=[file_path, config])
    - RabbitMQ: channel.basic_publish(exchange='', routing_key='documents', body=message)
    - Redis Queue: queue.enqueue(process_document, file_path, config)
    
    Example integration:
    ```python
    from celery import Celery
    celery_app = Celery('tasks', broker='redis://localhost:6379/0')
    
    @app.post("/api/process-async")
    async def process_async(file: UploadFile):
        # Save file
        file_path = save_file(file)
        
        # Send to queue
        task = celery_app.send_task(
            'process_document',
            args=[file_path, config]
        )
        
        return {"task_id": task.id}
    ```
    """
    raise HTTPException(
        status_code=501,
        detail="Async processing not implemented. Integrate with external queue system (Celery/RabbitMQ/etc.)"
    )


@app.get("/api/download/{doc_name}/{file_type}")
async def download_result(doc_name: str, file_type: str):
    """Download processing results"""
    
    if file_type not in ['chunks', 'xml', 'topics', 'markdown']:
        raise HTTPException(
            status_code=400, 
            detail=f"Invalid file_type. Must be one of: chunks, xml, topics, markdown"
        )
    
    # ⭐ 修复：添加多余的一层 doc_name
    output_dir = Path("outputs") / doc_name / doc_name  # 匹配实际的双层结构
    
    logger.info(f"Download request: doc_name={doc_name}, file_type={file_type}")
    logger.info(f"Looking in: {output_dir}")
    
    file_map = {
        "chunks": output_dir / "chunks.json",
        "xml": output_dir / "extraction_result" / "structured_analysis.xml",
        "topics": output_dir / "extraction_result" / "all_topics.json",
        "markdown": output_dir / f"{doc_name}.md"
    }
    
    file_path = file_map.get(file_type)
    
    logger.info(f"File path: {file_path}")
    logger.info(f"File exists: {file_path.exists() if file_path else False}")
    
    if not file_path or not file_path.exists():
        if output_dir.exists():
            existing = list(output_dir.rglob("*"))
            logger.error(f"Available files in {output_dir}:")
            for f in existing:
                if f.is_file():
                    logger.error(f"  - {f.relative_to(output_dir)}")
        else:
            logger.error(f"Output directory does not exist: {output_dir}")
        
        raise HTTPException(
            status_code=404,
            detail=f"File not found: {file_type}. Expected: {file_path}"
        )
    
    mime_types = {
        "chunks": "application/json",
        "xml": "application/xml",
        "topics": "application/json",
        "markdown": "text/markdown"
    }
    
    return FileResponse(
        path=str(file_path),
        filename=file_path.name,
        media_type=mime_types.get(file_type, "application/octet-stream")
    )


@app.get("/api/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "config_loaded": base_config is not None,
        "llm_model": base_config['llm']['model_name']
    }


# ==================== Startup ====================
if __name__ == "__main__":
    import uvicorn
    
    print("\n" + "="*80)
    print("🚀 Easy Knowledge Extractor API Server (同步版本)")
    print("="*80)
    print(f"📝 配置文件: config/config.yaml")
    print(f"🤖 LLM 模型: {base_config['llm']['model_name']}")
    print(f"✂️  分块器: {base_config['chunker']['type']}")
    print(f"📊 提取 XML: {base_config['extractor']['extract_xml']}")
    print(f"🏷️  提取主题: {base_config['extractor']['extract_topics']}")
    print("="*80)
    print(f"🌐 服务地址: http://0.0.0.0:8000")
    print(f"📚 API 文档: http://0.0.0.0:8000/docs")
    print("="*80)
    print("\n⚠️  同步处理模式 - 支持长时间任务（最长 30 分钟）")
    print("="*80 + "\n")
    
    uvicorn.run(
        "api:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info",
        # ⭐ 只保留有效的参数
        timeout_keep_alive=3600,      # 保持连接1小时（默认5秒）
        limit_concurrency=10,         # 限制并发连接数
        limit_max_requests=None,      # 不限制请求数（None 表示无限制）
    )