import os
import threading
from typing import Dict, TypedDict, List, Optional, Callable
from langgraph.graph import StateGraph, END
from langchain_google_genai import ChatGoogleGenerativeAI
from pypdf import PdfReader
import docx

from llama_index.core import SimpleDirectoryReader, VectorStoreIndex, Settings
from llama_index.core.postprocessor import LongContextReorder
from llama_index.llms.gemini import Gemini
from llama_index.embeddings.gemini import GeminiEmbedding

# ── Progress Tracking ─────────────────────────────────────────────────────────
_progress = threading.local()

def _emit(agent_key: str, status: str):
    """Emit a progress event to the callback registered for this thread."""
    cb = getattr(_progress, 'callback', None)
    if cb:
        cb(agent_key, status)


class AgentState(TypedDict):
    query: str
    documents: List[str]
    research_data: str
    facts_verified: bool
    contradictions: List[str]
    citations: List[str]
    summary: str
    final_report: str


def get_llm():
    api_key = os.environ.get("GOOGLE_API_KEY", "")
    if not api_key or api_key == "your_gemini_api_key_here":
        return None
    return ChatGoogleGenerativeAI(model="gemini-2.5-flash", google_api_key=api_key, temperature=0.2)


# ── Document Extraction Helpers ───────────────────────────────────────────────

def extract_text_from_pdf(file_path: str) -> str:
    try:
        reader = PdfReader(file_path)
        text = ""
        for page in reader.pages:
            page_text = page.extract_text()
            if page_text:
                text += page_text + "\n"
        return text
    except Exception as e:
        return f"Error reading PDF {file_path}: {str(e)}"


def extract_text_from_docx(file_path: str) -> str:
    try:
        doc = docx.Document(file_path)
        return "\n".join([para.text for para in doc.paragraphs])
    except Exception as e:
        return f"Error reading Word document {file_path}: {str(e)}"


def extract_multimodal_content(file_path: str, api_key: str) -> str:
    """
    Multimodal PDF understanding via Gemini Vision.
    Uploads the PDF to Gemini and uses the vision model to analyze
    figures, tables, charts, and visual layouts that text extraction misses.
    """
    try:
        import google.generativeai as genai
        genai.configure(api_key=api_key)

        model = genai.GenerativeModel("gemini-2.0-flash")
        uploaded_file = genai.upload_file(file_path)

        response = model.generate_content([
            uploaded_file,
            (
                "Analyze this document visually. Focus on elements that plain text "
                "extraction would miss:\n"
                "1. Describe all figures, charts, and diagrams in detail\n"
                "2. Reproduce tables with their data in a structured format\n"
                "3. Note any visual formatting, highlighted sections, or annotations\n"
                "4. Describe any images, logos, or graphical elements\n"
                "If there are no visual elements beyond plain text, respond with "
                "'No visual elements found.'"
            )
        ])

        try:
            genai.delete_file(uploaded_file.name)
        except Exception:
            pass

        return response.text if response.text else ""
    except Exception as e:
        print(f"[MULTIMODAL] Vision analysis failed for {file_path}: {e}")
        return ""


# ── Agent Functions ───────────────────────────────────────────────────────────

def research_agent(state: AgentState) -> Dict:
    _emit("research", "running")
    query = state.get("query", "")
    docs = state.get("documents", [])

    api_key = os.environ.get("GOOGLE_API_KEY", "")
    if not api_key or api_key == "your_gemini_api_key_here":
        _emit("research", "done")
        return {"research_data": "No API Key configured. Please add one to use the AI features."}

    # Step 1: Multimodal PDF understanding via Gemini Vision
    multimodal_text = ""
    for doc_path in docs:
        if doc_path.lower().endswith(".pdf"):
            visual_content = extract_multimodal_content(doc_path, api_key)
            if visual_content and "No visual elements found" not in visual_content:
                multimodal_text += f"\n--- Visual Analysis: {os.path.basename(doc_path)} ---\n{visual_content}\n"

    # Step 2: Configure LlamaIndex for RAG pipeline
    Settings.llm = Gemini(model_name="models/gemini-2.0-flash", api_key=api_key)
    Settings.embed_model = GeminiEmbedding(model_name="models/text-embedding-004", api_key=api_key)

    try:
        documents = SimpleDirectoryReader(input_files=docs).load_data()
        index = VectorStoreIndex.from_documents(documents)

        # ── RAG Fusion: generate query variants and fuse results ──
        llm = get_llm()
        query_variants = [query]
        if llm:
            try:
                variant_prompt = (
                    f"Generate 3 alternative search queries for the following research question. "
                    f"Each variant should approach the topic from a different angle.\n"
                    f"Original query: \"{query}\"\n"
                    f"Return ONLY the 3 queries, one per line, no numbering or bullets."
                )
                variant_response = llm.invoke(variant_prompt).content
                for line in variant_response.strip().split("\n"):
                    line = line.strip().strip("-•*1234567890.")
                    if line:
                        query_variants.append(line)
            except Exception as e:
                print(f"[RAG FUSION] Query variant generation failed: {e}")

        # Retrieve nodes for each query variant
        retriever = index.as_retriever(similarity_top_k=5)
        all_nodes = []
        node_scores = {}  # node_id -> list of ranks
        for q_idx, q in enumerate(query_variants):
            nodes = retriever.retrieve(q)
            for rank, node in enumerate(nodes):
                nid = node.node_id
                all_nodes.append(node)
                if nid not in node_scores:
                    node_scores[nid] = []
                node_scores[nid].append(rank + 1)  # 1-indexed rank

        # Reciprocal Rank Fusion (RRF) scoring
        k = 60  # standard RRF constant
        rrf_scores = {}
        for nid, ranks in node_scores.items():
            rrf_scores[nid] = sum(1.0 / (k + r) for r in ranks)

        # Deduplicate and sort by RRF score
        seen = set()
        unique_nodes = []
        for node in all_nodes:
            if node.node_id not in seen:
                seen.add(node.node_id)
                unique_nodes.append(node)
        fused_nodes = sorted(unique_nodes, key=lambda n: rrf_scores.get(n.node_id, 0), reverse=True)

        # ── Context reordering (Lost in the Middle mitigation) ──
        reorder = LongContextReorder()
        reordered_nodes = reorder.postprocess_nodes(fused_nodes[:10])

        # ── LLM-based Context Compression ──
        top_nodes = reordered_nodes[:6]
        if llm:
            compressed_chunks = []
            for node in top_nodes:
                try:
                    compress_prompt = (
                        f"Extract ONLY the information relevant to the query \"{query}\" "
                        f"from the following text. Remove irrelevant details, boilerplate, "
                        f"and filler. Keep specific facts, data, and findings.\n\n"
                        f"Text:\n{node.get_content()[:3000]}"
                    )
                    compressed = llm.invoke(compress_prompt).content
                    source = node.metadata.get('file_name', 'Unknown')
                    compressed_chunks.append(f"--- Source: {source} ---\n{compressed}")
                except Exception:
                    source = node.metadata.get('file_name', 'Unknown')
                    compressed_chunks.append(f"--- Source: {source} ---\n{node.get_content()[:2000]}")
            rag_text = "\n\n".join(compressed_chunks)
        else:
            rag_text = "\n\n".join([
                f"--- Source: {n.metadata.get('file_name', 'Unknown')} ---\n{n.get_content()}"
                for n in top_nodes
            ])

        combined = rag_text
        if multimodal_text:
            combined += "\n\n--- MULTIMODAL VISUAL ANALYSIS ---\n" + multimodal_text

        _emit("research", "done")
        return {"research_data": combined[:30000]}

    except Exception as e:
        print(f"LlamaIndex advanced RAG failed: {e}. Falling back to simple parsing.")
        extracted_text = ""
        for doc_path in docs:
            doc_lower = doc_path.lower()
            if doc_lower.endswith(".pdf") or doc_lower.endswith(".docx") or doc_lower.endswith(".doc"):
                extracted_text += f"\n--- Source: {os.path.basename(doc_path)} ---\n"
                if doc_lower.endswith(".pdf"):
                    extracted_text += extract_text_from_pdf(doc_path)
                else:
                    extracted_text += extract_text_from_docx(doc_path)

        if multimodal_text:
            extracted_text += "\n\n--- MULTIMODAL VISUAL ANALYSIS ---\n" + multimodal_text

        _emit("research", "done")
        return {"research_data": extracted_text[:30000]}


def fact_verification_agent(state: AgentState) -> Dict:
    _emit("verify", "running")
    llm = get_llm()
    query = state.get("query", "")
    research_data = state.get("research_data", "")

    if not llm:
        _emit("verify", "done")
        return {
            "facts_verified": True,
            "contradictions": ["(LLM not configured)"],
            "citations": []
        }

    prompt = f"""
    Analyze the following research data based on the user query: "{query}"
    Identify any contradictions within the sources. 
    Also, extract key citations/sources mentioned.
    
    Research Data:
    {research_data}
    
    Respond strictly in this format:
    CONTRADICTIONS:
    - [list contradictions or 'None found']
    CITATIONS:
    - [list sources/citations]
    """

    try:
        response = llm.invoke(prompt).content

        contradictions = []
        citations = []

        lines = response.split('\n')
        current_section = None
        for line in lines:
            line = line.strip()
            if line.startswith("CONTRADICTIONS:"):
                current_section = "C"
            elif line.startswith("CITATIONS:"):
                current_section = "R"
            elif line.startswith("-") and current_section == "C":
                contradictions.append(line[1:].strip())
            elif line.startswith("-") and current_section == "R":
                citations.append(line[1:].strip())

        _emit("verify", "done")
        return {
            "facts_verified": True,
            "contradictions": contradictions if contradictions else ["None found"],
            "citations": citations
        }
    except Exception as e:
        _emit("verify", "done")
        return {"facts_verified": False, "contradictions": [str(e)], "citations": []}


def summarizer_agent(state: AgentState) -> Dict:
    _emit("summarize", "running")
    llm = get_llm()
    query = state.get("query", "")
    research_data = state.get("research_data", "")

    if not llm:
        _emit("summarize", "done")
        return {"summary": "Please provide a valid GOOGLE_API_KEY to generate a summary."}

    prompt = f"""
    Write a comprehensive summary of the research data that answers the query: "{query}"
    
    Research Data:
    {research_data}
    """

    try:
        response = llm.invoke(prompt).content
        _emit("summarize", "done")
        return {"summary": response}
    except Exception as e:
        _emit("summarize", "done")
        return {"summary": f"Failed to summarize: {str(e)}"}


def report_writer_agent(state: AgentState) -> Dict:
    _emit("report", "running")
    llm = get_llm()
    summary = state.get("summary", "")
    citations = state.get("citations", [])
    contradictions = state.get("contradictions", [])
    query = state.get("query", "")

    if not llm:
        # Fallback to template if no LLM
        report_sections = ["# Research Report", f"\n## Summary\n{summary}"]
        if contradictions and contradictions != ["(LLM not configured)"]:
            report_sections.append("\n## Contradiction Analysis")
            for c in contradictions:
                report_sections.append(f"- {c}")
        if citations:
            report_sections.append("\n## Sources & Citations")
            for c in citations:
                report_sections.append(f"- {c}")
        _emit("report", "done")
        return {"final_report": "\n".join(report_sections)}

    citations_text = "\n".join(f"- {c}" for c in citations) if citations else "None available"
    contradictions_text = "\n".join(f"- {c}" for c in contradictions) if contradictions else "None found"

    prompt = f"""Write a well-structured research report in Markdown based on the following inputs.

Original Query: "{query}"

Summary of Findings:
{summary}

Contradictions Found:
{contradictions_text}

Sources & Citations:
{citations_text}

Structure the report with these sections:
1. "# Research Report" - title
2. "## Key Findings" - the main findings that answer the query
3. "## Detailed Analysis" - deeper analysis of the research data
4. "## Contradiction Analysis" - discuss any contradictions found (if applicable)
5. "## Sources & Citations" - list all sources
6. "## Conclusion" - brief concluding remarks

Write in a clear, academic tone. Use bullet points where appropriate."""

    try:
        response = llm.invoke(prompt).content
        _emit("report", "done")
        return {"final_report": response}
    except Exception as e:
        _emit("report", "done")
        return {"final_report": f"# Research Report\n\n## Summary\n{summary}\n\n_Report generation error: {e}_"}


# ── LangGraph Workflow ────────────────────────────────────────────────────────
workflow = StateGraph(AgentState)

workflow.add_node("research", research_agent)
workflow.add_node("verify", fact_verification_agent)
workflow.add_node("summarize", summarizer_agent)
workflow.add_node("write_report", report_writer_agent)

workflow.set_entry_point("research")
workflow.add_edge("research", "verify")
workflow.add_edge("verify", "summarize")
workflow.add_edge("summarize", "write_report")
workflow.add_edge("write_report", END)

compiled_workflow = workflow.compile()


def run_research_workflow(
    query: str,
    documents: List[str],
    progress_callback: Optional[Callable[[str, str], None]] = None,
) -> AgentState:
    _progress.callback = progress_callback

    initial_state = AgentState(
        query=query,
        documents=documents,
        research_data="",
        facts_verified=False,
        contradictions=[],
        citations=[],
        summary="",
        final_report=""
    )
    result = compiled_workflow.invoke(initial_state)

    _progress.callback = None
    return result
