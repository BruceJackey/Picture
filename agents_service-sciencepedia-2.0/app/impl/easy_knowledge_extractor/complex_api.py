
import os
import sys
import uuid
import shutil
import yaml
import re
from pathlib import Path
from typing import List, Optional, Dict, Any
from datetime import datetime
from enum import Enum

from fastapi import FastAPI, File, UploadFile, BackgroundTasks, HTTPException, Query, Body
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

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
    save_to_json,
    load_from_json
)

# Import Pipeline
from pipelines.basic_pipeline import Basic_Pipeline, load_config


# ==================== Data Models ====================

class TaskStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class ConfigOverride(BaseModel):
    """Configuration override options"""
    chunker_type: Optional[str] = Field(None, description="Chunker type: simple/llm")
    chunk_size: Optional[int] = Field(None, ge=100, le=10000, description="Chunk size")
    overlap: Optional[int] = Field(None, ge=0, le=2000, description="Overlap size")
    extract_xml: Optional[bool] = Field(None, description="Whether to extract XML knowledge")
    extract_topics: Optional[bool] = Field(None, description="Whether to extract topics")
    max_topics: Optional[int] = Field(None, ge=1, le=50, description="Maximum number of topics")
    max_workers: Optional[int] = Field(None, ge=1, le=32, description="Number of concurrent workers")


class TaskInfo(BaseModel):
    """Task information"""
    task_id: str
    status: TaskStatus
    created_at: str
    updated_at: Optional[str] = None
    filename: str
    file_type: str
    config_override: Optional[ConfigOverride] = None
    progress: Optional[Dict[str, Any]] = None
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


class TaskResponse(BaseModel):
    """Task response"""
    task_id: str
    status: TaskStatus
    message: str


class BatchUploadRequest(BaseModel):
    """Batch upload request"""
    config_override: Optional[ConfigOverride] = None


# ==================== Global Task Manager ====================

class TaskManager:
    """Task manager for handling document processing tasks"""
    
    def __init__(self, base_config_path: str = "config/config.yaml"):
        self.tasks: Dict[str, TaskInfo] = {}
        self.base_upload_dir = Path("uploads")
        self.base_output_dir = Path("outputs")
        self.base_upload_dir.mkdir(exist_ok=True)
        self.base_output_dir.mkdir(exist_ok=True)
        
        # Load base configuration
        self.base_config_path = base_config_path
        self.base_config = self._load_base_config()
        
        # Create log directory
        log_dir = Path(self.base_config.get('log_file', 'output/pipeline.log')).parent
        log_dir.mkdir(exist_ok=True, parents=True)
    
    def _load_base_config(self) -> Dict[str, Any]:
        """Load base configuration file"""
        if not os.path.exists(self.base_config_path):
            raise FileNotFoundError(f"Configuration file not found: {self.base_config_path}")
        
        with open(self.base_config_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Replace environment variables
        pattern = re.compile(r'\$\{([^}]+)\}')
        content = pattern.sub(lambda m: os.environ.get(m.group(1), m.group(0)), content)
        
        return yaml.safe_load(content)
    
    def create_task(self, filename: str, file_type: str, config_override: Optional[ConfigOverride] = None) -> str:
        """Create a new task"""
        task_id = str(uuid.uuid4())
        task_info = TaskInfo(
            task_id=task_id,
            status=TaskStatus.PENDING,
            created_at=datetime.now().isoformat(),
            filename=filename,
            file_type=file_type,
            config_override=config_override
        )
        self.tasks[task_id] = task_info
        return task_id
    
    def update_task(self, task_id: str, **kwargs):
        """Update task status"""
        if task_id in self.tasks:
            kwargs['updated_at'] = datetime.now().isoformat()
            for key, value in kwargs.items():
                setattr(self.tasks[task_id], key, value)
    
    def get_task(self, task_id: str) -> Optional[TaskInfo]:
        """Get task information"""
        return self.tasks.get(task_id)
    
    def get_all_tasks(self) -> List[TaskInfo]:
        """Get all tasks"""
        return list(self.tasks.values())
    
    def get_task_config(self, task_id: str) -> Dict[str, Any]:
        """Get complete task configuration (base config + overrides)"""
        import copy
        config = copy.deepcopy(self.base_config)
        
        task = self.get_task(task_id)
        if task and task.config_override:
            override = task.config_override
            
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
        
        # Set task-specific output directory
        config['output_dir'] = str(self.base_output_dir / task_id)
        config['log_file'] = f'logs/task_{task_id}.log'
        
        return config
    
    def cleanup_task(self, task_id: str, keep_results: bool = False):
        """Clean up task-related files"""
        task = self.get_task(task_id)
        if task:
            # Delete uploaded files
            upload_dir = self.base_upload_dir / task_id
            if upload_dir.exists():
                shutil.rmtree(upload_dir)
            
            # Optionally delete output files
            if not keep_results:
                output_dir = self.base_output_dir / task_id
                if output_dir.exists():
                    shutil.rmtree(output_dir)
            
            # Delete task record
            del self.tasks[task_id]


# ==================== FastAPI Application ====================

app = FastAPI(
    title="Easy Knowledge Extractor",
    description="Easy document knowledge extraction service - supports PDF/Markdown parsing, chunking, and knowledge extraction",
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

# Global instances
task_manager = TaskManager(base_config_path="config/config.yaml")
logger = setup_logger('EasyKnowledgeExtractor', log_file='logs/api.log')


# ==================== Helper Functions ====================

async def process_document_task(task_id: str, file_path: str):
    """Background task for document processing"""
    try:
        task_manager.update_task(
            task_id, 
            status=TaskStatus.PROCESSING,
            progress={'step': '1/4', 'message': 'Initializing processing pipeline'}
        )
        logger.info(f"Starting task: {task_id}")
        
        # Get task configuration
        config = task_manager.get_task_config(task_id)
        
        # Initialize PDF parser if needed
        pdf_parser = None
        file_ext = Path(file_path).suffix.lower()
        if file_ext == '.pdf':
            mathpix_api_id = config['parser']['mathpix_api_id']
            mathpix_api_key = config['parser']['mathpix_api_key']
            
            if not mathpix_api_id or not mathpix_api_key:
                raise ValueError("PDF processing requires Mathpix API configuration (MATHAPI_ID, MATHPIX_API_KEY)")
            
            pdf_parser = MathpixParser(api_id=mathpix_api_id, api_key=mathpix_api_key)
            logger.info(f"PDF parser initialized: {task_id}")
        
        task_manager.update_task(
            task_id,
            progress={'step': '2/4', 'message': 'Creating processing pipeline'}
        )
        
        # Create Pipeline instance
        pipeline = Basic_Pipeline(config, pdf_parser=pdf_parser)
        
        task_manager.update_task(
            task_id,
            progress={'step': '3/4', 'message': 'Processing document...'}
        )
        
        # Process document
        result = pipeline.process_document(file_path, doc_name=task_id)
        
        # Update task status
        if result['status'] == 'success':
            task_manager.update_task(
                task_id,
                status=TaskStatus.COMPLETED,
                result={
                    'chunks_count': result['chunks_count'],
                    'file_type': result['file_type'],
                    'output_dir': result['output_dir'],
                    'has_xml': 'xml' in result.get('results', {}),
                    'has_topics': 'topics' in result.get('results', {}),
                },
                progress={'step': '4/4', 'message': 'Processing completed'}
            )
            logger.info(f"Task completed: {task_id} - {result['chunks_count']} chunks")
        else:
            task_manager.update_task(
                task_id,
                status=TaskStatus.FAILED,
                error=result.get('error', 'Unknown error')
            )
            logger.error(f"Task failed: {task_id} - {result.get('error')}")
    
    except Exception as e:
        import traceback
        error_detail = f"{str(e)}\n{traceback.format_exc()}"
        logger.error(f"Task exception: {task_id} - {error_detail}")
        task_manager.update_task(
            task_id,
            status=TaskStatus.FAILED,
            error=str(e)
        )


# ==================== API Endpoints ====================

@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "service": "Easy Knowledge Extractor",
        "version": "1.0.0",
        "config": {
            "llm_model": task_manager.base_config['llm']['model_name'],
            "chunker_type": task_manager.base_config['chunker']['type'],
            "extract_xml": task_manager.base_config['extractor']['extract_xml'],
            "extract_topics": task_manager.base_config['extractor']['extract_topics']
        },
        "endpoints": {
            "upload": "POST /api/upload",
            "batch_upload": "POST /api/batch-upload",
            "status": "GET /api/tasks/{task_id}",
            "download": "GET /api/tasks/{task_id}/download",
            "list": "GET /api/tasks",
            "config": "GET /api/config"
        }
    }


@app.get("/api/config")
async def get_config():
    """Get current configuration"""
    config = task_manager.base_config.copy()
    
    # Hide sensitive information
    if 'api_key' in config.get('llm', {}):
        config['llm']['api_key'] = '***' if config['llm']['api_key'] else None
    if 'mathpix_api_id' in config.get('parser', {}):
        config['parser']['mathpix_api_id'] = '***' if config['parser']['mathpix_api_id'] else None
    if 'mathpix_api_key' in config.get('parser', {}):
        config['parser']['mathpix_api_key'] = '***' if config['parser']['mathpix_api_key'] else None
    
    return config


@app.post("/api/upload", response_model=TaskResponse)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(..., description="PDF or Markdown file"),
    config_override: Optional[str] = Body(None, description="Configuration override (JSON string)")
):
    """
    Upload a single document and start processing
    
    - **file**: PDF or Markdown/TXT file
    - **config_override**: Optional configuration override (JSON format)
    
    Example config override:
    ```json
    {
        "chunker_type": "llm",
        "extract_xml": true,
        "extract_topics": false,
        "max_workers": 8
    }
    ```
    """
    # Validate file type
    file_ext = Path(file.filename).suffix.lower()
    if file_ext not in ['.pdf', '.md', '.markdown', '.txt']:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file format: {file_ext}. Supported formats: .pdf, .md, .markdown, .txt"
        )
    
    # Parse config override
    override = None
    if config_override:
        try:
            import json
            override_dict = json.loads(config_override)
            override = ConfigOverride(**override_dict)
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Failed to parse config override: {str(e)}")
    
    # Create task
    task_id = task_manager.create_task(
        filename=file.filename,
        file_type=file_ext[1:],
        config_override=override
    )
    
    # Save uploaded file
    upload_dir = task_manager.base_upload_dir / task_id
    upload_dir.mkdir(exist_ok=True)
    file_path = upload_dir / file.filename
    
    try:
        with open(file_path, "wb") as buffer:
            content = await file.read()
            buffer.write(content)
        
        logger.info(f"File uploaded: {task_id} - {file.filename} ({len(content)} bytes)")
    except Exception as e:
        task_manager.cleanup_task(task_id)
        raise HTTPException(status_code=500, detail=f"Failed to save file: {str(e)}")
    
    # Add background task
    background_tasks.add_task(
        process_document_task,
        task_id=task_id,
        file_path=str(file_path)
    )
    
    return TaskResponse(
        task_id=task_id,
        status=TaskStatus.PENDING,
        message=f"Task created, starting to process document: {file.filename}"
    )


@app.post("/api/batch-upload", response_model=List[TaskResponse])
async def batch_upload_documents(
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(..., description="Multiple document files"),
    config_override: Optional[str] = Body(None, description="Configuration override (JSON string)")
):
    """
    Batch upload multiple documents
    
    - **files**: Multiple PDF or Markdown files
    - **config_override**: Configuration override applied to all files
    """
    if len(files) > 50:
        raise HTTPException(status_code=400, detail="Maximum 50 files per batch upload")
    
    # Parse config override
    override = None
    if config_override:
        try:
            import json
            override_dict = json.loads(config_override)
            override = ConfigOverride(**override_dict)
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Failed to parse config override: {str(e)}")
    
    responses = []
    
    for file in files:
        file_ext = Path(file.filename).suffix.lower()
        if file_ext not in ['.pdf', '.md', '.markdown', '.txt']:
            logger.warning(f"Skipping unsupported file: {file.filename}")
            continue
        
        # Create task
        task_id = task_manager.create_task(
            filename=file.filename,
            file_type=file_ext[1:],
            config_override=override
        )
        
        # Save file
        upload_dir = task_manager.base_upload_dir / task_id
        upload_dir.mkdir(exist_ok=True)
        file_path = upload_dir / file.filename
        
        try:
            with open(file_path, "wb") as buffer:
                content = await file.read()
                buffer.write(content)
            
            # Add background task
            background_tasks.add_task(
                process_document_task,
                task_id=task_id,
                file_path=str(file_path)
            )
            
            responses.append(TaskResponse(
                task_id=task_id,
                status=TaskStatus.PENDING,
                message=f"Task created: {file.filename}"
            ))
            
            logger.info(f"Batch upload: {task_id} - {file.filename}")
        
        except Exception as e:
            logger.error(f"Batch upload failed: {file.filename} - {str(e)}")
            task_manager.cleanup_task(task_id)
    
    return responses


@app.get("/api/tasks/{task_id}", response_model=TaskInfo)
async def get_task_status(task_id: str):
    """Query task status"""
    task = task_manager.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@app.get("/api/tasks")
async def list_tasks(
    status: Optional[TaskStatus] = Query(None, description="Filter by status"),
    limit: int = Query(default=50, ge=1, le=500, description="Number of tasks to return"),
    offset: int = Query(default=0, ge=0, description="Offset for pagination")
):
    """List all tasks"""
    tasks = task_manager.get_all_tasks()
    
    # Filter by status
    if status:
        tasks = [t for t in tasks if t.status == status]
    
    # Sort by creation time (descending)
    tasks.sort(key=lambda x: x.created_at, reverse=True)
    
    # Pagination
    total = len(tasks)
    tasks = tasks[offset:offset + limit]
    
    return {
        "total": total,
        "offset": offset,
        "limit": limit,
        "tasks": tasks
    }


@app.get("/api/tasks/{task_id}/download")
async def download_results(
    task_id: str,
    file_type: str = Query(
        default="chunks",
        regex="^(chunks|xml|topics|markdown|all)$",
        description="File type: chunks/xml/topics/markdown/all"
    )
):
    """
    Download processing results
    
    - **chunks**: Chunk results (JSON)
    - **xml**: XML knowledge (JSON)
    - **topics**: Topic extraction (JSON)
    - **markdown**: Converted Markdown (MD, PDF only)
    - **all**: All results packaged (ZIP)
    """
    task = task_manager.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    if task.status != TaskStatus.COMPLETED:
        raise HTTPException(
            status_code=400, 
            detail=f"Task not completed, current status: {task.status}"
        )
    
    output_dir = task_manager.base_output_dir / task_id / task_id
    
    # Package all results
    if file_type == "all":
        import zipfile
        from io import BytesIO
        
        zip_buffer = BytesIO()
        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
            for file_path in output_dir.rglob('*'):
                if file_path.is_file():
                    arcname = file_path.relative_to(output_dir)
                    zip_file.write(file_path, arcname)
        
        zip_buffer.seek(0)
        
        from fastapi.responses import StreamingResponse
        return StreamingResponse(
            zip_buffer,
            media_type="application/zip",
            headers={"Content-Disposition": f"attachment; filename={task_id}.zip"}
        )
    
    # Single file
    file_map = {
        "chunks": output_dir / "chunks.json",
        "xml": output_dir / "xml_knowledge.json",
        "topics": output_dir / "topics.json",
        "markdown": output_dir / f"{task_id}.md"
    }
    
    file_path = file_map.get(file_type)
    if not file_path or not file_path.exists():
        raise HTTPException(
            status_code=404, 
            detail=f"File not found: {file_type} (feature may not be enabled or processing failed)"
        )
    
    return FileResponse(
        path=str(file_path),
        filename=file_path.name,
        media_type="application/octet-stream"
    )


@app.delete("/api/tasks/{task_id}")
async def delete_task(
    task_id: str,
    keep_results: bool = Query(default=False, description="Whether to keep result files")
):
    """
    Delete a task
    
    - **keep_results**: If true, keep output files and only delete uploaded files and task record
    """
    task = task_manager.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    task_manager.cleanup_task(task_id, keep_results=keep_results)
    logger.info(f"Task deleted: {task_id} (keep_results={keep_results})")
    
    return {
        "message": "Task deleted",
        "task_id": task_id,
        "results_kept": keep_results
    }


@app.get("/api/health")
async def health_check():
    """Health check endpoint"""
    tasks = task_manager.get_all_tasks()
    
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "config_loaded": task_manager.base_config is not None,
        "llm_model": task_manager.base_config['llm']['model_name'],
        "tasks": {
            "total": len(tasks),
            "pending": len([t for t in tasks if t.status == TaskStatus.PENDING]),
            "processing": len([t for t in tasks if t.status == TaskStatus.PROCESSING]),
            "completed": len([t for t in tasks if t.status == TaskStatus.COMPLETED]),
            "failed": len([t for t in tasks if t.status == TaskStatus.FAILED])
        }
    }


# ==================== Startup Configuration ====================

if __name__ == "__main__":
    import uvicorn
    
    # Ensure necessary directories exist
    Path("logs").mkdir(exist_ok=True)
    Path("uploads").mkdir(exist_ok=True)
    Path("outputs").mkdir(exist_ok=True)
    
    print("\n" + "="*70)
    print("🚀 Easy Knowledge Extractor API Server")
    print("="*70)
    print(f"📝 Config file: config/config.yaml")
    print(f"🤖 LLM model: {task_manager.base_config['llm']['model_name']}")
    print(f"✂️  Chunker: {task_manager.base_config['chunker']['type']}")
    print(f"📊 Extract XML: {task_manager.base_config['extractor']['extract_xml']}")
    print(f"🏷️  Extract topics: {task_manager.base_config['extractor']['extract_topics']}")
    print("="*70)
    print(f"🌐 Server address: http://0.0.0.0:8000")
    print(f"📚 API docs: http://0.0.0.0:8000/docs")
    print("="*70 + "\n")
    
    uvicorn.run(
        "api:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )
