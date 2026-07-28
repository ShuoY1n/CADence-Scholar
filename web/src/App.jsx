import { Children, cloneElement, isValidElement, useMemo, useState } from 'react'
import { motion } from 'framer-motion'
import Markdown from 'react-markdown'
import remarkMath from 'remark-math'
import rehypeKatex from 'rehype-katex'
import './App.css'

function ShimmerButton({ children, disabled, ...props }) {
  return (
    <button className="shimmer-btn" disabled={disabled} {...props}>
      <span>{children}</span>
    </button>
  )
}

function formatAnswer(text) {
  // LLMs often emit LaTeX-escaped underscores; KaTeX needs real _ for subscripts.
  return text.replace(/\\_/g, '_')
}

function replaceCites(children, sourcesById) {
  return Children.map(children, (child, index) => {
    if (typeof child === 'string') {
      // Match [S1], [s1, s2], [S1, S2], etc.
      return child.split(/(\[[^\]]+\])/g).map((part, i) => {
        if (!part.startsWith('[') || !/[Ss]\d+/.test(part)) return part

        return (
          <span key={`${index}-${i}`}>
            {part.split(/([Ss]\d+)/g).map((bit, j) => {
              const match = bit.match(/^[Ss](\d+)$/)
              if (!match) return bit
              const source = sourcesById[`S${match[1]}`]
              if (!source) return bit
              return (
                <span
                  key={j}
                  className="cite"
                  title={`${source.title}\np. ${source.page}\n${Number(source.score).toFixed(3)}`}
                >
                  {bit}
                </span>
              )
            })}
          </span>
        )
      })
    }

    if (isValidElement(child) && child.props.children != null) {
      return cloneElement(child, {
        children: replaceCites(child.props.children, sourcesById),
      })
    }

    return child
  })
}

function addPdfFiles(current, incoming) {
  const pdfs = [...incoming].filter((f) => f.name.toLowerCase().endsWith('.pdf'))
  const byName = new Map(current.map((f) => [f.name, f]))
  for (const file of pdfs) byName.set(file.name, file)
  return [...byName.values()]
}

export default function App() {
  const [files, setFiles] = useState([])
  const [dragging, setDragging] = useState(false)
  const [paperId, setPaperId] = useState('')
  const [uploadResults, setUploadResults] = useState([])
  const [question, setQuestion] = useState('')
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')

  const status = useMemo(() => {
    if (busy === 'upload') return 'Indexing papers…'
    if (busy === 'ask') return 'Searching & answering…'
    return ''
  }, [busy])

  const sourcesById = useMemo(() => {
    const map = {}
    for (const source of result?.sources || []) map[source.source_id] = source
    return map
  }, [result?.sources])

  const markdownComponents = useMemo(() => {
    const wrap = (Tag) =>
      function CiteTag({ children, ...props }) {
        return <Tag {...props}>{replaceCites(children, sourcesById)}</Tag>
      }
    return {
      p: wrap('p'),
      li: wrap('li'),
      strong: wrap('strong'),
      em: wrap('em'),
      h1: wrap('h1'),
      h2: wrap('h2'),
      h3: wrap('h3'),
    }
  }, [sourcesById])

  async function uploadPapers() {
    if (!files.length) return
    setError('')
    setBusy('upload')
    setUploadResults([])

    try {
      const body = new FormData()
      for (const file of files) body.append('files', file)
      const res = await fetch('/papers', { method: 'POST', body })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'Upload failed')
      setUploadResults(data.results || [])
      const firstNew = (data.results || []).find((item) => item.paper_id && !item.duplicate && !item.error)
      if (firstNew?.paper_id) setPaperId(firstNew.paper_id)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy('')
    }
  }

  async function askQuestion(e) {
    e.preventDefault()
    if (!question.trim()) return
    setError('')
    setBusy('ask')
    setResult(null)

    try {
      const res = await fetch('/questions', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          question: question.trim(),
          paper_id: paperId.trim() || null,
        }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'Question failed')
      setResult(data)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy('')
    }
  }

  function onDrop(e) {
    e.preventDefault()
    setDragging(false)
    if (e.dataTransfer.files?.length) {
      setFiles((current) => addPdfFiles(current, e.dataTransfer.files))
    }
  }

  return (
    <div className="page">
      <div className="orb orb-a" aria-hidden />
      <div className="orb orb-b" aria-hidden />

      <motion.header
        className="hero"
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.55, ease: [0.22, 1, 0.36, 1] }}
      >
        <p className="eyebrow">Research RAG</p>
        <h1>CADence Scholar</h1>
        <p className="lede">
          Upload a paper, ask a question, get cited answers from the text itself.
        </p>
      </motion.header>

      <motion.main
        className="workspace"
        initial={{ opacity: 0, y: 24 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.12, duration: 0.55, ease: [0.22, 1, 0.36, 1] }}
      >
        <section className="panel">
          <div className="panel-head">
            <h2>1. Upload</h2>
            <p>PDF only. Select multiple files — duplicates are skipped.</p>
          </div>

          <label
            className={`dropzone ${dragging ? 'is-dragging' : ''} ${files.length ? 'has-file' : ''}`}
            onDragOver={(e) => {
              e.preventDefault()
              setDragging(true)
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={onDrop}
          >
            <span className="dropzone-beam" aria-hidden />
            <span className="dropzone-label">
              {files.length
                ? `${files.length} PDF${files.length === 1 ? '' : 's'} selected`
                : 'Drop PDFs here, or click to browse'}
            </span>
            <input
              type="file"
              accept="application/pdf,.pdf"
              multiple
              onChange={(e) => {
                if (e.target.files?.length) {
                  setFiles((current) => addPdfFiles(current, e.target.files))
                }
              }}
            />
          </label>

          {!!files.length && (
            <ul className="file-list">
              {files.map((file) => (
                <li key={file.name}>{file.name}</li>
              ))}
            </ul>
          )}

          <div className="row">
            <ShimmerButton disabled={!files.length || !!busy} onClick={uploadPapers}>
              {busy === 'upload' ? 'Indexing…' : 'Ingest papers'}
            </ShimmerButton>
          </div>

          {!!uploadResults.length && (
            <ul className="upload-results">
              {uploadResults.map((item) => (
                <li key={`${item.filename}-${item.paper_id || item.error}`}>
                  {item.error ? (
                    <span className="hint error">
                      <strong>{item.filename}</strong> — {item.error}
                    </span>
                  ) : item.duplicate ? (
                    <span className="hint">
                      <strong>{item.filename}</strong> — already indexed · id{' '}
                      <code>{item.paper_id}</code>
                    </span>
                  ) : (
                    <span className="hint success">
                      <strong>{item.title || item.filename}</strong> · {item.chunks_stored} chunks
                      · id <code>{item.paper_id}</code>
                    </span>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="panel">
          <div className="panel-head">
            <h2>2. Ask</h2>
            <p>Optional paper id scopes the search to one document.</p>
          </div>

          <form className="ask-form" onSubmit={askQuestion}>
            <label className="field">
              <span>Paper id</span>
              <input
                value={paperId}
                onChange={(e) => setPaperId(e.target.value)}
                placeholder="Leave blank to search all papers"
              />
            </label>

            <label className="field">
              <span>Question</span>
              <textarea
                rows={4}
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="What method do the authors propose?"
                required
                minLength={3}
              />
            </label>

            <ShimmerButton type="submit" disabled={!!busy || question.trim().length < 3}>
              {busy === 'ask' ? 'Thinking…' : 'Ask Scholar'}
            </ShimmerButton>
          </form>
        </section>

        {(status || error || result) && (
          <section className="panel result-panel">
            <div className="panel-head">
              <h2>Answer</h2>
              {status && <p className="hint">{status}</p>}
              {error && <p className="hint error">{error}</p>}
            </div>

            {result && (
              <>
                <article className="answer">
                  <div className="markdown">
                    <Markdown
                      remarkPlugins={[remarkMath]}
                      rehypePlugins={[rehypeKatex]}
                      components={markdownComponents}
                    >
                      {formatAnswer(result.answer)}
                    </Markdown>
                  </div>
                  <p className={`badge ${result.citations_valid ? 'ok' : 'bad'}`}>
                    {result.citations_valid ? 'Citations valid' : 'Citations need review'}
                  </p>
                </article>

                {!!result.sources?.length && (
                  <div className="sources">
                    <h3>Sources</h3>
                    <ul>
                      {result.sources.map((source) => (
                        <li key={source.source_id}>
                          <div className="source-meta">
                            <strong>{source.source_id}</strong>
                            <span>{source.title}</span>
                            <span>p. {source.page}</span>
                            <span>{Number(source.score).toFixed(3)}</span>
                          </div>
                          <p>{source.text}</p>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </>
            )}
          </section>
        )}
      </motion.main>
    </div>
  )
}
