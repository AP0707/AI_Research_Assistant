import os
from typing import Dict, TypedDict, List
from langgraph.graph import StateGraph, END
from langchain_google_genai import ChatGoogleGenerativeAI
from pypdf import PdfReader
import docx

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
    # Default to a mock if no key is provided, to prevent crashing
    if not api_key or api_key == "your_gemini_api_key_here":
        return None
    return ChatGoogleGenerativeAI(model="gemini-2.5-flash", google_api_key=api_key, temperature=0.2)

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

def research_agent(state: AgentState) -> Dict:
    query = state.get("query", "")
    docs = state.get("documents", [])
    
    extracted_text = ""
    for doc_path in docs:
        doc_lower = doc_path.lower()
        if doc_lower.endswith(".pdf") or doc_lower.endswith(".docx") or doc_lower.endswith(".doc"):
            extracted_text += f"\n--- Source: {os.path.basename(doc_path)} ---\n"
            if doc_lower.endswith(".pdf"):
                extracted_text += extract_text_from_pdf(doc_path)
            else:
                extracted_text += extract_text_from_docx(doc_path)
            
    # For now, just pass the extracted text as research data
    return {"research_data": extracted_text[:30000]} # Limit to 30k chars for safety

def fact_verification_agent(state: AgentState) -> Dict:
    llm = get_llm()
    query = state.get("query", "")
    research_data = state.get("research_data", "")
    
    if not llm:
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
                
        return {
            "facts_verified": True,
            "contradictions": contradictions if contradictions else ["None found"],
            "citations": citations
        }
    except Exception as e:
        return {"facts_verified": False, "contradictions": [str(e)], "citations": []}

def summarizer_agent(state: AgentState) -> Dict:
    llm = get_llm()
    query = state.get("query", "")
    research_data = state.get("research_data", "")
    
    if not llm:
        return {"summary": "Please provide a valid GOOGLE_API_KEY to generate a summary."}
        
    prompt = f"""
    Write a comprehensive summary of the research data that answers the query: "{query}"
    
    Research Data:
    {research_data}
    """
    
    try:
        response = llm.invoke(prompt).content
        return {"summary": response}
    except Exception as e:
        return {"summary": f"Failed to summarize: {str(e)}"}

def report_writer_agent(state: AgentState) -> Dict:
    summary = state.get("summary", "")
    citations = state.get("citations", [])
    contradictions = state.get("contradictions", [])
    
    report_sections = [
        "# Research Report",
        f"\n## Summary\n{summary}"
    ]
    
    if contradictions and contradictions != ["(LLM not configured)"]:
        report_sections.append("\n## Contradiction Analysis")
        for contradiction in contradictions:
            report_sections.append(f"- {contradiction}")
            
    if citations:
        report_sections.append("\n## Sources & Citations")
        for citation in citations:
            report_sections.append(f"- {citation}")
            
    return {"final_report": "\n".join(report_sections)}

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

app = workflow.compile()

def run_research_workflow(query: str, documents: List[str]) -> AgentState:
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
    return app.invoke(initial_state)
