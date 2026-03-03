import { useState, useRef, useEffect } from 'react';

function App() {
  const [filePath, setFilePath] = useState('source.py');
  const [fileContent, setFileContent] = useState('');
  const [repoUrl, setRepoUrl] = useState('');
  const [bugDescription, setBugDescription] = useState('');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [logLines, setLogLines] = useState([]);
  const logEndRef = useRef(null);

  const appendLog = (line) => {
    setLogLines((prev) => [...prev, { time: new Date().toLocaleTimeString(), text: line }]);
  };

  useEffect(() => {
    logEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [logLines]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setResult(null);
    setLogLines([]);
    setLoading(true);
    try {
      const body = {
        file_path: filePath || 'source.py',
        bug_description: bugDescription,
        max_iterations: 5,
      };
      if (repoUrl.trim()) {
        body.repo_file_url = repoUrl.trim();
      } else if (fileContent.trim()) {
        body.file_content = fileContent.trim();
      } else {
        setError('Provide either file content or a repo file URL.');
        setLoading(false);
        return;
      }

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
            if (event.type === 'progress') {
              appendLog(event.message);
            } else if (event.type === 'done') {
              appendLog('Pipeline finished.');
              setResult(event.result);
            } else if (event.type === 'error') {
              appendLog('Error: ' + (event.detail || 'Unknown'));
              setError(event.detail || 'Pipeline error');
            }
          } catch (_) {
            // skip malformed lines
          }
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

  return (
    <div className="app">
      <h1>Bug Fix Pipeline</h1>
      <p className="subtitle">Provide a file (or repo link) and a bug description. Watch the pipeline log below; max 5 iterations for now.</p>

      <form onSubmit={handleSubmit} className="form">
        <label>File path (e.g. <code>source.py</code>)</label>
        <input
          type="text"
          value={filePath}
          onChange={(e) => setFilePath(e.target.value)}
          placeholder="source.py"
        />
        <label>Repo file URL (optional)</label>
        <input
          type="url"
          value={repoUrl}
          onChange={(e) => setRepoUrl(e.target.value)}
          placeholder="https://raw.githubusercontent.com/..."
        />
        <label>Or paste source code</label>
        <textarea
          value={fileContent}
          onChange={(e) => setFileContent(e.target.value)}
          placeholder="# Paste Python source here if not using URL"
          rows={8}
        />
        <label>Bug description *</label>
        <textarea
          value={bugDescription}
          onChange={(e) => setBugDescription(e.target.value)}
          placeholder="Describe the bug in natural language..."
          rows={4}
          required
        />
        <button type="submit" disabled={loading}>
          {loading ? 'Running pipeline…' : 'Run pipeline'}
        </button>
      </form>

      {error && <div className="error">{error}</div>}

      {(loading || logLines.length > 0) && (
        <div className="activity-log">
          <h3>Pipeline activity</h3>
          <div className="log-content">
            {logLines.map((entry, i) => (
              <div key={i} className="log-line">
                <span className="log-time">[{entry.time}]</span> {entry.text}
              </div>
            ))}
            <div ref={logEndRef} />
          </div>
        </div>
      )}

      {result && (
        <div className="result">
          <h2>Result</h2>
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
        </div>
      )}
    </div>
  );
}

export default App;
