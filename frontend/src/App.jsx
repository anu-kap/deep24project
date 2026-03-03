import { useState, useRef, useEffect } from 'react';

const INPUT_PASTE = 'paste';
const INPUT_FILE = 'file';
const INPUT_FOLDER = 'folder';
const INPUT_URL = 'url';

function App() {
  const [inputMode, setInputMode] = useState(INPUT_PASTE);
  const [filePath, setFilePath] = useState('source.py');
  const [fileContent, setFileContent] = useState('');
  const [repoUrl, setRepoUrl] = useState('');
  const [bugDescription, setBugDescription] = useState('');
  const [uploadedFileName, setUploadedFileName] = useState('');
  const [folderFiles, setFolderFiles] = useState([]);
  const [selectedFolderFile, setSelectedFolderFile] = useState(null);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [logLines, setLogLines] = useState([]);
  const [stepDetails, setStepDetails] = useState([]);
  const logEndRef = useRef(null);
  const fileInputRef = useRef(null);
  const folderInputRef = useRef(null);

  const appendLog = (line) => {
    setLogLines((prev) => [...prev, { time: new Date().toLocaleTimeString(), text: line }]);
  };

  useEffect(() => {
    logEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [logLines]);

  const readFile = (file) =>
    new Promise((resolve, reject) => {
      const r = new FileReader();
      r.onload = () => resolve(r.result);
      r.onerror = () => reject(new Error('Could not read file'));
      r.readAsText(file, 'utf-8');
    });

  const handleFileSelect = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const content = await readFile(file);
      setFileContent(content);
      setFilePath(file.name);
      setUploadedFileName(file.name);
    } catch (err) {
      setError(err.message || 'Failed to read file');
    }
    e.target.value = '';
  };

  const handleFolderSelect = async (e) => {
    const files = Array.from(e.target.files || []);
    if (files.length === 0) return;
    const withContent = await Promise.all(
      files.map(async (f) => ({ file: f, content: await readFile(f).catch(() => '') }))
    );
    setFolderFiles(withContent);
    const firstPy = withContent.find(({ file }) => file.name.endsWith('.py'));
    setSelectedFolderFile(firstPy || withContent[0]);
    if (firstPy) {
      setFileContent(firstPy.content);
      setFilePath(firstPy.file.name);
    } else if (withContent[0]) {
      setFileContent(withContent[0].content);
      setFilePath(withContent[0].file.name);
    }
    e.target.value = '';
  };

  const handleFolderFileClick = (item) => {
    setSelectedFolderFile(item);
    setFileContent(item.content);
    setFilePath(item.file.name);
  };

  const getRequestBody = () => {
    const body = {
      file_path: filePath || 'source.py',
      bug_description: bugDescription.trim(),
      max_iterations: 5,
    };
    if (inputMode === INPUT_URL && repoUrl.trim()) {
      body.repo_file_url = repoUrl.trim();
      return body;
    }
    if (inputMode === INPUT_PASTE && fileContent.trim()) {
      body.file_content = fileContent.trim();
      return body;
    }
    if ((inputMode === INPUT_FILE || inputMode === INPUT_FOLDER) && fileContent.trim()) {
      body.file_content = fileContent.trim();
      return body;
    }
    return null;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setResult(null);
    setLogLines([]);
    setStepDetails([]);
    const body = getRequestBody();
    if (!body) {
      setError('Add your code: paste it, upload a file/folder, or enter a repo URL.');
      return;
    }
    if (!bugDescription.trim()) {
      setError('Please describe the bug.');
      return;
    }
    setLoading(true);
    try {
      const res = await fetch('/api/analyze/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      if (!res.ok) {
        const text = await res.text();
        let data;
        try {
          data = text.length ? JSON.parse(text) : null;
        } catch {
          throw new Error(text || res.statusText || 'Request failed');
        }
        const detail = data?.detail;
        const msg = Array.isArray(detail)
          ? detail.map((d) => d.msg || JSON.stringify(d)).join('; ')
          : typeof detail === 'string'
            ? detail
            : data?.message || `Request failed (${res.status})`;
        throw new Error(msg);
      }
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() || '';
        for (const line of lines) {
          if (!line.trim()) continue;
          try {
            const event = JSON.parse(line);
            if (event.type === 'progress') appendLog(event.message);
            else if (event.type === 'step_detail') {
              setStepDetails((prev) => [
                ...prev,
                {
                  id: `step-${prev.length}-${event.iteration}-${event.step}`,
                  iteration: event.iteration,
                  step: event.step,
                  title: event.title,
                  content: event.content || '',
                  stderr: event.stderr || '',
                  expanded: false,
                },
              ]);
            } else if (event.type === 'done') {
              appendLog('Pipeline finished.');
              setResult(event.result);
            } else if (event.type === 'error') {
              appendLog('Error: ' + (event.detail || 'Unknown'));
              setError(event.detail || 'Pipeline error');
            }
          } catch (_) {}
        }
      }
      if (buffer.trim()) {
        try {
          const event = JSON.parse(buffer);
          if (event.type === 'done') setResult(event.result);
          if (event.type === 'error') setError(event.detail || 'Pipeline error');
        } catch (_) {}
      }
    } catch (err) {
      setError(err.message || 'Something went wrong');
      appendLog('Failed: ' + (err.message || 'Unknown error'));
    } finally {
      setLoading(false);
    }
  };

  const canSubmit =
    bugDescription.trim() &&
    (inputMode === INPUT_URL
      ? repoUrl.trim()
      : inputMode === INPUT_PASTE
        ? fileContent.trim()
        : fileContent.trim());

  return (
    <div className="app">
      <header className="app-header">
        <h1>Bug Fix Pipeline</h1>
        <p className="tagline">Describe the bug, add your code. We generate tests, run them, and fix.</p>
      </header>

      {/* Input screen */}
      <section className="screen">
        <form onSubmit={handleSubmit}>
        <h2 className="screen-title">Source code</h2>
        <div className="tabs">
          <button
            type="button"
            className={`tab ${inputMode === INPUT_PASTE ? 'active' : ''}`}
            onClick={() => setInputMode(INPUT_PASTE)}
          >
            Paste
          </button>
          <button
            type="button"
            className={`tab ${inputMode === INPUT_FILE ? 'active' : ''}`}
            onClick={() => setInputMode(INPUT_FILE)}
          >
            File
          </button>
          <button
            type="button"
            className={`tab ${inputMode === INPUT_FOLDER ? 'active' : ''}`}
            onClick={() => setInputMode(INPUT_FOLDER)}
          >
            Folder
          </button>
          <button
            type="button"
            className={`tab ${inputMode === INPUT_URL ? 'active' : ''}`}
            onClick={() => setInputMode(INPUT_URL)}
          >
            URL
          </button>
        </div>

        {inputMode === INPUT_PASTE && (
          <div className="form-group">
            <label>Paste your code</label>
            <textarea
              className="large"
              value={fileContent}
              onChange={(e) => setFileContent(e.target.value)}
              placeholder="# Paste Python source here..."
              rows={10}
            />
            <label style={{ marginTop: '0.5rem' }}>File name (e.g. source.py)</label>
            <input
              type="text"
              value={filePath}
              onChange={(e) => setFilePath(e.target.value)}
              placeholder="source.py"
            />
          </div>
        )}

        {inputMode === INPUT_FILE && (
          <div className="form-group">
            <label>Upload a file</label>
            <div
              className="upload-zone"
              onClick={() => fileInputRef.current?.click()}
              onDragOver={(e) => {
                e.preventDefault();
                e.currentTarget.classList.add('dragover');
              }}
              onDragLeave={(e) => e.currentTarget.classList.remove('dragover')}
              onDrop={(e) => {
                e.preventDefault();
                e.currentTarget.classList.remove('dragover');
                const file = e.dataTransfer.files?.[0];
                if (file) {
                  readFile(file).then((content) => {
                    setFileContent(content);
                    setFilePath(file.name);
                    setUploadedFileName(file.name);
                  });
                }
              }}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".py,text/plain,application/javascript"
                onChange={handleFileSelect}
              />
              <div className="icon">📄</div>
              <div className="hint">Click or drop a file</div>
              {uploadedFileName && <div className="file-name">{uploadedFileName}</div>}
            </div>
          </div>
        )}

        {inputMode === INPUT_FOLDER && (
          <div className="form-group">
            <label>Upload a folder</label>
            <div
              className="upload-zone"
              onClick={() => folderInputRef.current?.click()}
            >
              <input
                ref={folderInputRef}
                type="file"
                webkitDirectory
                multiple
                onChange={handleFolderSelect}
              />
              <div className="icon">📁</div>
              <div className="hint">Click to choose a folder</div>
            </div>
            {folderFiles.length > 0 && (
              <div className="file-list">
                {folderFiles.map((item, i) => (
                  <div
                    key={i}
                    className={selectedFolderFile === item ? 'selected' : ''}
                    onClick={() => handleFolderFileClick(item)}
                    role="button"
                    tabIndex={0}
                    onKeyDown={(e) => e.key === 'Enter' && handleFolderFileClick(item)}
                  >
                    {item.file.name}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {inputMode === INPUT_URL && (
          <div className="form-group">
            <label>Repo or raw file URL</label>
            <input
              type="url"
              value={repoUrl}
              onChange={(e) => setRepoUrl(e.target.value)}
              placeholder="https://raw.githubusercontent.com/..."
            />
            <label style={{ marginTop: '0.75rem' }}>File name (e.g. utils.py)</label>
            <input
              type="text"
              value={filePath}
              onChange={(e) => setFilePath(e.target.value)}
              placeholder="source.py"
            />
          </div>
        )}

        <div className="form-group">
          <label>Bug description</label>
          <textarea
            value={bugDescription}
            onChange={(e) => setBugDescription(e.target.value)}
            placeholder="Describe the bug in plain language..."
            rows={3}
          />
        </div>

        <button
          type="submit"
          className={`btn-primary ${loading ? 'loading' : ''}`}
          disabled={loading || !canSubmit}
        >
          {loading ? 'Running…' : 'Run pipeline'}
        </button>
        </form>
      </section>

      {error && <div className="error-banner">{error}</div>}

      {(loading || logLines.length > 0) && (
        <section className="screen activity-log">
          <h2 className="screen-title">Pipeline activity</h2>
          <div className="log-content">
            {logLines.map((entry, i) => (
              <div key={i} className="log-line">
                <span className="log-time">[{entry.time}]</span>
                <span>{entry.text}</span>
              </div>
            ))}
            <div ref={logEndRef} />
          </div>
          {stepDetails.length > 0 && (
            <div className="step-details">
              <h3 className="step-details-title">Per-step output (expand to see)</h3>
              {stepDetails.map((s) => (
                <div key={s.id} className="step-card">
                  <button
                    type="button"
                    className="step-card-header"
                    onClick={() => setStepDetails((prev) => prev.map((x) => (x.id === s.id ? { ...x, expanded: !x.expanded } : x)))}
                  >
                    <span className="step-card-title">Iteration {s.iteration} — {s.title}</span>
                    <span className="step-card-chevron">{s.expanded ? '▼' : '▶'}</span>
                  </button>
                  {s.expanded && (
                    <div className="step-card-body">
                      {s.content && (
                        <pre><code>{s.content}</code></pre>
                      )}
                      {s.stderr && (
                        <>
                          <h4 className="step-card-stderr-label">stderr</h4>
                          <pre className="step-card-stderr">{s.stderr}</pre>
                        </>
                      )}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {result && (
        <section className="screen result">
          <h2 className="screen-title">Result</h2>
          <p className={`status ${result.success ? 'pass' : 'fail'}`}>
            {result.success ? 'Success' : 'Failed'}: {result.message}
            {result.iterations_used != null && ` (${result.iterations_used} iteration(s))`}
          </p>
          {result.generated_tests && (
            <section>
              <h3>Generated tests</h3>
              <pre><code>{result.generated_tests}</code></pre>
            </section>
          )}
          {result.test_stdout && (
            <section>
              <h3>Test output</h3>
              <pre><code>{result.test_stdout}</code></pre>
            </section>
          )}
          {result.test_stderr && (
            <section>
              <h3>Test stderr</h3>
              <pre><code>{result.test_stderr}</code></pre>
            </section>
          )}
          {result.test_error && (
            <section>
              <h3>Test error</h3>
              <pre><code>{result.test_error}</code></pre>
            </section>
          )}
          {result.patched_content && (
            <section>
              <h3>Patched code</h3>
              <pre><code>{result.patched_content}</code></pre>
            </section>
          )}
        </section>
      )}
    </div>
  );
}

export default App;
