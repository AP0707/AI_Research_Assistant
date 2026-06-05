import React, { useState } from 'react';
import axios from 'axios';
import {
  Upload, Search, FileText, Loader2, Link as LinkIcon,
  CheckCircle, Brain, Shield, PenLine, BookOpen, Trash2, Copy, Check
} from 'lucide-react';
import './index.css';

const AGENTS = [
  { key: 'research',  icon: BookOpen, label: 'Research Agent',      sub: 'Extracting document text' },
  { key: 'verify',    icon: Shield,   label: 'Fact Verification',    sub: 'Checking contradictions' },
  { key: 'summarize', icon: Brain,    label: 'Summarizer Agent',     sub: 'Building knowledge summary' },
  { key: 'report',    icon: PenLine,  label: 'Report Writer',        sub: 'Compiling final report' },
];

function formatFileSize(bytes) {
  if (bytes < 1024) return bytes + ' B';
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
  return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
}

function App() {
  const [files, setFiles]               = useState([]);
  const [urls, setUrls]                 = useState('');
  const [query, setQuery]               = useState('');
  const [isUploading, setIsUploading]   = useState(false);
  const [isResearching, setIsResearching] = useState(false);
  const [report, setReport]             = useState('');
  const [uploadedDocs, setUploadedDocs] = useState([]);
  const [activeStep, setActiveStep]     = useState(-1);
  const [doneSteps, setDoneSteps]       = useState([]);
  const [copied, setCopied]             = useState(false);
  const [dragActive, setDragActive]     = useState(false);
  const [error, setError]               = useState('');

  const handleFileChange = (e) => {
    if (e.target.files) setFiles(Array.from(e.target.files));
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setDragActive(false);
    const dropped = Array.from(e.dataTransfer.files).filter(f =>
      f.name.toLowerCase().match(/\.(pdf|doc|docx)$/)
    );
    if (dropped.length) setFiles(prev => [...prev, ...dropped]);
  };

  const removeFile = (idx) => setFiles(f => f.filter((_, i) => i !== idx));

  const extractError = (err) => {
    const detail = err.response?.data?.detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) return detail.map(d => d.msg).join(', ');
    return err.message || 'An unexpected error occurred.';
  };

  const handleUpload = async (e) => {
    e.preventDefault();
    if (files.length === 0 && !urls.trim()) return;
    setError('');
    setIsUploading(true);
    const formData = new FormData();
    files.forEach(f => formData.append('files', f));
    if (urls.trim()) formData.append('urls', urls);

    try {
      const res = await axios.post('http://localhost:8000/api/upload', formData);
      setUploadedDocs(prev => [...prev, ...res.data.files.map(f => f.path)]);
      setFiles([]);
      setUrls('');
    } catch (err) {
      setError(extractError(err));
    } finally {
      setIsUploading(false);
    }
  };

  const simulateProgress = () => {
    setDoneSteps([]);
    setActiveStep(0);
    const delays = [0, 8000, 16000, 24000];
    delays.forEach((delay, idx) => {
      setTimeout(() => {
        setActiveStep(idx);
        if (idx > 0) setDoneSteps(prev => [...prev, idx - 1]);
      }, delay);
    });
  };

  const handleResearch = async (e) => {
    e.preventDefault();
    if (!query.trim()) return;
    setError('');
    setReport('');
    setIsResearching(true);
    simulateProgress();

    try {
      const res = await axios.post(
        `http://localhost:8000/api/research?query=${encodeURIComponent(query)}`,
        { document_paths: uploadedDocs }
      );
      setDoneSteps([0, 1, 2, 3]);
      setActiveStep(-1);
      setReport(res.data.report);
    } catch (err) {
      setError(extractError(err));
      setReport('');
      setActiveStep(-1);
      setDoneSteps([]);
    } finally {
      setIsResearching(false);
    }
  };

  const copyReport = () => {
    navigator.clipboard.writeText(report);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const clearAll = () => {
    setUploadedDocs([]);
    setReport('');
    setQuery('');
    setFiles([]);
    setUrls('');
    setDoneSteps([]);
    setActiveStep(-1);
    setError('');
  };

  return (
    <div className="app-wrapper">
      {/* Navbar */}
      <nav className="navbar">
        <div className="navbar-brand">
          <div className="brand-icon">🔬</div>
          <span className="brand-name">Research Assistant</span>
        </div>
        <div className="navbar-status">
          <span className="status-dot"></span>
          AI Engine Online
        </div>
      </nav>

      <div className="main-layout">
        {/* ── SIDEBAR ── */}
        <aside className="sidebar">

          {/* Upload card */}
          <div className="card">
            <div className="card-title">
              <Upload size={16} /> Upload Sources
            </div>

            {/* Drop zone */}
            <div
              className={`upload-zone ${dragActive ? 'drag-active' : ''}`}
              onDragOver={(e) => { e.preventDefault(); setDragActive(true); }}
              onDragLeave={() => setDragActive(false)}
              onDrop={handleDrop}
            >
              <input type="file" multiple accept=".pdf,.doc,.docx" onChange={handleFileChange} />
              <div className="upload-zone-icon">📄</div>
              <div className="upload-zone-text">Drop files or click to browse</div>
              <div className="upload-zone-subtext">PDF, DOC, DOCX supported</div>
            </div>

            {/* Pending files */}
            {files.length > 0 && (
              <div className="file-list" style={{ marginTop: '0.75rem' }}>
                {files.map((f, i) => (
                  <div className="file-item" key={i}>
                    <FileText size={14} className="file-item-icon" />
                    <span className="file-item-name">{f.name}</span>
                    <span className="file-item-size">{formatFileSize(f.size)}</span>
                    <button
                      onClick={() => removeFile(i)}
                      style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'var(--text-muted)', display: 'flex', alignItems: 'center' }}
                    >
                      <Trash2 size={12} />
                    </button>
                  </div>
                ))}
              </div>
            )}

            {/* URL input */}
            <div style={{ marginTop: '0.75rem' }}>
              <div className="input-with-icon">
                <LinkIcon size={14} className="input-icon" />
                <input
                  type="text"
                  className="form-input with-icon"
                  placeholder="Paste web URL (optional)"
                  value={urls}
                  onChange={e => setUrls(e.target.value)}
                />
              </div>
            </div>

            {error && (
              <div style={{ marginTop: '0.75rem', padding: '8px 12px', background: 'rgba(239,68,68,0.1)', border: '1px solid rgba(239,68,68,0.3)', borderRadius: 'var(--radius-sm)', fontSize: '0.78rem', color: '#f87171' }}>
                {error}
              </div>
            )}

            <button
              className="btn btn-primary"
              style={{ marginTop: '0.75rem' }}
              onClick={handleUpload}
              disabled={isUploading || (files.length === 0 && !urls.trim())}
            >
              {isUploading ? <><Loader2 size={15} className="spinner" /> Processing...</> : <><Upload size={15} /> Process Documents</>}
            </button>
          </div>

          {/* Uploaded docs */}
          {uploadedDocs.length > 0 && (
            <div className="card">
              <div className="card-title">
                <CheckCircle size={16} style={{ color: 'var(--success)' }} />
                Ready for Analysis
                <span style={{ marginLeft: 'auto', fontSize: '0.72rem', background: 'var(--success-bg)', border: '1px solid var(--success-border)', color: 'var(--success)', padding: '2px 8px', borderRadius: '20px' }}>
                  {uploadedDocs.length}
                </span>
              </div>
              <div className="uploaded-docs">
                {uploadedDocs.map((doc, i) => (
                  <div className="uploaded-doc-item" key={i}>
                    <CheckCircle size={13} />
                    {doc.split('/').pop()}
                  </div>
                ))}
              </div>
              <button className="btn btn-secondary" style={{ marginTop: '0.75rem' }} onClick={clearAll}>
                <Trash2 size={14} /> Clear All
              </button>
            </div>
          )}

          {/* Agent steps */}
          {(isResearching || doneSteps.length > 0) && (
            <div className="card">
              <div className="card-title"><Brain size={16} /> Agent Pipeline</div>
              <div className="agent-steps">
                {AGENTS.map((step, idx) => {
                  const Icon = step.icon;
                  const isActive = activeStep === idx;
                  const isDone = doneSteps.includes(idx);
                  return (
                    <div className="agent-step" key={step.key}>
                      <div className={`step-circle ${isActive ? 'active' : ''} ${isDone ? 'done' : ''}`}>
                        {isDone ? <Check size={12} /> : <Icon size={12} />}
                      </div>
                      <div>
                        <div className={`step-label ${isActive ? 'active' : ''} ${isDone ? 'done' : ''}`}>
                          {step.label}
                        </div>
                        <div className="step-sublabel">{step.sub}</div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

        </aside>

        {/* ── CONTENT AREA ── */}
        <main className="content-area">

          {/* Query card */}
          <div className="card">
            <div className="query-header">
              <div className="card-title" style={{ margin: 0 }}>
                <Search size={16} /> Research Query
              </div>
              {uploadedDocs.length === 0 && (
                <span style={{ fontSize: '0.72rem', color: 'var(--warning)', background: 'rgba(245,158,11,0.1)', border: '1px solid rgba(245,158,11,0.25)', padding: '3px 10px', borderRadius: '20px' }}>
                  ⚠ Upload a document first
                </span>
              )}
            </div>

            <textarea
              className="query-textarea"
              placeholder="Ask a research question about your documents... e.g., 'Summarize the key concepts of database joins' or 'What are the main findings?'"
              value={query}
              onChange={e => setQuery(e.target.value)}
              rows={5}
            />
            <div className="char-count">{query.length} characters</div>

            <button
              className="btn btn-primary"
              style={{ marginTop: '1rem' }}
              onClick={handleResearch}
              disabled={isResearching || !query.trim()}
            >
              {isResearching
                ? <><Loader2 size={16} className="spinner" /> Running 4-Agent Pipeline...</>
                : <><Brain size={16} /> Generate AI Report</>
              }
            </button>
          </div>

          {/* Report or empty state */}
          {!report && !isResearching && (
            <div className="empty-state">
              <div className="empty-state-icon">🧠</div>
              <div className="empty-state-title">Your report will appear here</div>
              <div className="empty-state-text">
                Upload documents, enter your research question,<br />and let the 4-agent AI pipeline do the work.
              </div>
            </div>
          )}

          {report && (
            <div className="report-card">
              <div className="report-header">
                <div className="report-title">
                  <FileText size={16} /> Generated Report
                </div>
                <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
                  <span className="report-badge">AI Generated</span>
                  <button
                    className="btn btn-secondary"
                    style={{ width: 'auto', padding: '4px 12px', fontSize: '0.78rem' }}
                    onClick={copyReport}
                  >
                    {copied ? <><Check size={13} /> Copied!</> : <><Copy size={13} /> Copy</>}
                  </button>
                </div>
              </div>
              <div className="report-body">{report}</div>
            </div>
          )}

        </main>
      </div>
    </div>
  );
}

export default App;
