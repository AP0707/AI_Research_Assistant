import os
from dotenv import load_dotenv
load_dotenv()

import asyncio
import re
import json
import queue
import threading
from typing import List, Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

from app.agents.workflow import run_research_workflow

# ── Constants ────────────────────────────────────────────────────────────────
MAX_FILE_SIZE_MB     = 10
MAX_FILE_SIZE_BYTES  = MAX_FILE_SIZE_MB * 1024 * 1024
MAX_QUERY_LENGTH     = 2000
REPORT_TIMEOUT_SEC   = 180
ALLOWED_EXTENSIONS   = {'.pdf', '.doc', '.docx'}
ALLOWED_MIME_TYPES   = {
    'application/pdf',
    'application/msword',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
}

# Prompt injection patterns
INJECTION_PATTERNS = [
    r'ignore (all |previous |prior )?instructions',
    r'disregard (all |previous |prior )?instructions',
    r'forget (all |previous |prior )?instructions',
    r'you are now',
    r'act as (a |an )?',
    r'jailbreak',
    r'pretend (you are|to be)',
    r'override (system|prompt)',
    r'bypass (safety|filter|guardrail)',
    r'do anything now',
    r'<\|.*?\|>',
    r'\[system\]',
]
INJECTION_RE = re.compile('|'.join(INJECTION_PATTERNS), re.IGNORECASE)

# ── Rate limiter ──────────────────────────────────────────────────────────────
limiter = Limiter(key_func=get_remote_address)

# ── Startup validation ────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    api_key = os.environ.get("GOOGLE_API_KEY", "")
    if not api_key or api_key == "your_gemini_api_key_here":
        print("[STARTUP WARNING] GOOGLE_API_KEY is not set. AI features will not work.")
    else:
        print(f"[STARTUP] GOOGLE_API_KEY loaded ({len(api_key)} chars). AI engine ready.")
    yield

# ── App ───────────────────────────────────────────────────────────────────────
app = FastAPI(title="Multi-Agent Research API", version="2.0.0", lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
os.makedirs(UPLOAD_DIR, exist_ok=True)


# ── Guardrail helpers ─────────────────────────────────────────────────────────
def check_prompt_injection(text: str):
    if INJECTION_RE.search(text):
        raise HTTPException(
            status_code=400,
            detail="Guardrail: Potential prompt injection detected. Please enter a genuine research query."
        )

def check_query_length(query: str):
    if len(query.strip()) == 0:
        raise HTTPException(status_code=400, detail="Guardrail: Query cannot be empty.")
    if len(query) > MAX_QUERY_LENGTH:
        raise HTTPException(
            status_code=400,
            detail=f"Guardrail: Query too long ({len(query)} chars). Maximum is {MAX_QUERY_LENGTH} characters."
        )


# ── Endpoints ─────────────────────────────────────────────────────────────────
@app.get("/api/health")
def health_check():
    api_key = os.environ.get("GOOGLE_API_KEY", "")
    return {
        "status": "ok",
        "ai_configured": bool(api_key and api_key != "your_gemini_api_key_here"),
    }


@app.post("/api/upload")
@limiter.limit("20/minute")
async def upload_documents(
    request: Request,
    files: List[UploadFile] = File(default=[]),
    urls: Optional[str] = Form(default=None),
):
    uploaded_files_info = []

    if files:
        for file in files:
            # 1. Extension check
            ext = os.path.splitext(file.filename)[1].lower()
            if ext not in ALLOWED_EXTENSIONS:
                raise HTTPException(
                    status_code=400,
                    detail=f"Guardrail: Extension '{ext}' is not allowed. Only PDF and Word documents are accepted."
                )

            # 2. MIME type check
            if file.content_type not in ALLOWED_MIME_TYPES:
                raise HTTPException(
                    status_code=400,
                    detail=f"Guardrail: MIME type '{file.content_type}' is not allowed."
                )

            # 3. Read content
            content = await file.read()

            # 4. Empty file check
            if len(content) == 0:
                raise HTTPException(
                    status_code=400,
                    detail=f"Guardrail: '{file.filename}' is empty. Please upload a valid document."
                )

            # 5. File size check
            if len(content) > MAX_FILE_SIZE_BYTES:
                size_mb = len(content) / (1024 * 1024)
                raise HTTPException(
                    status_code=413,
                    detail=f"Guardrail: '{file.filename}' is {size_mb:.1f} MB. Maximum allowed size is {MAX_FILE_SIZE_MB} MB."
                )

            # 6. Directory traversal prevention
            safe_filename = os.path.basename(file.filename)
            file_path = os.path.join(UPLOAD_DIR, safe_filename)

            with open(file_path, "wb") as buffer:
                buffer.write(content)

            uploaded_files_info.append({"filename": safe_filename, "path": file_path})

    parsed_urls = [u.strip() for u in urls.split(",")] if urls else []

    return {"status": "success", "files": uploaded_files_info, "urls": parsed_urls}


class ResearchRequest(BaseModel):
    document_paths: List[str] = []


@app.post("/api/research")
@limiter.limit("5/minute")
async def generate_research_report(request: Request, query: str, req: ResearchRequest):
    # Guardrail: query length & injection
    check_query_length(query)
    check_prompt_injection(query)

    progress_queue: queue.Queue = queue.Queue()
    result_holder: dict = {}
    error_holder: dict = {}

    def progress_callback(agent_key: str, status: str):
        progress_queue.put({"type": "progress", "agent": agent_key, "status": status})

    def run_workflow():
        try:
            result = run_research_workflow(query, req.document_paths, progress_callback)
            final_report = result.get("final_report", "").strip()
            if not final_report:
                error_holder["error"] = (
                    "Guardrail: The AI returned an empty report. "
                    "Try rephrasing your query or uploading a different document."
                )
            else:
                result_holder["report"] = final_report
        except Exception as e:
            error_holder["error"] = str(e)
        finally:
            progress_queue.put(None)  # Signal: workflow finished

    worker = threading.Thread(target=run_workflow, daemon=True)
    worker.start()

    async def event_stream():
        while True:
            try:
                event = progress_queue.get(timeout=REPORT_TIMEOUT_SEC)
            except queue.Empty:
                yield f"data: {json.dumps({'type': 'error', 'detail': f'Report generation timed out after {REPORT_TIMEOUT_SEC}s.'})}\n\n"
                break

            if event is None:
                # Workflow finished
                if error_holder:
                    yield f"data: {json.dumps({'type': 'error', 'detail': error_holder['error']})}\n\n"
                else:
                    yield f"data: {json.dumps({'type': 'complete', 'report': result_holder.get('report', '')})}\n\n"
                break
            else:
                yield f"data: {json.dumps(event)}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")
