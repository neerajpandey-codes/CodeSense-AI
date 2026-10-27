import { ChangeEvent, useEffect, useState } from 'react'
import {
  Activity, ArrowRight, ArrowUpRight, Bot, Boxes, Bug,
  ChevronDown, CircleHelp, Command, GitBranch, GitPullRequest, Layers3,
  MessageSquareText, Plus, Search, Settings2, ShieldCheck, Sparkles,
  Upload, Waypoints,
} from 'lucide-react'

type View = 'overview' | 'map' | 'ask' | 'bugs' | 'fixes'

type LanguageSummary = { name: string; file_count: number }

type MapFile = { path: string; type: 'file'; language: string }
type MapDirectory = { path: string; type: 'directory'; children: MapNode[] }
type MapNode = MapFile | MapDirectory

type RepositoryMap = {
  repository_id: string
  summary: {
    total_files: number
    total_folders: number
    languages: LanguageSummary[]
  }
  structure: MapNode[]
}

type ApiError = { error?: { message?: string } }

const views: { id: View; label: string; icon: typeof Layers3 }[] = [
  { id: 'overview', label: 'Overview', icon: Layers3 },
  { id: 'map', label: 'Codebase map', icon: Waypoints },
  { id: 'ask', label: 'Ask your code', icon: MessageSquareText },
  { id: 'bugs', label: 'Bug detective', icon: Bug },
  { id: 'fixes', label: 'Fix review', icon: GitPullRequest },
]

function readView(): View {
  const candidate = window.location.hash.replace('#/', '') as View
  return views.some((view) => view.id === candidate) ? candidate : 'overview'
}

function App() {
  const [activeView, setActiveView] = useState<View>(readView)
  const [repositoryId, setRepositoryId] = useState(
    () => window.localStorage.getItem('codesense.repositoryId') ?? '',
  )

  useEffect(() => {
    const onHashChange = () => setActiveView(readView())
    window.addEventListener('hashchange', onHashChange)
    return () => window.removeEventListener('hashchange', onHashChange)
  }, [])

  const navigate = (view: View) => {
    window.location.hash = `/${view}`
    setActiveView(view)
  }

  const connectRepository = (id: string) => {
    window.localStorage.setItem('codesense.repositoryId', id)
    setRepositoryId(id)
  }

  return (
    <div className="app-shell">
      <aside className="sidebar" aria-label="Main navigation">
        <a className="brand" href="#/overview" onClick={() => navigate('overview')}>
          <span className="brand-mark"><Bot size={20} strokeWidth={2.2} /></span>
          <span>codesense<span className="brand-ai">.ai</span></span>
        </a>

        <button className="repo-switcher" aria-label="Choose repository">
          <span className="repo-avatar"><Command size={15} /></span>
          <span className="repo-copy"><strong>Your workspace</strong><small>{repositoryId ? 'Repository connected' : 'No repository connected'}</small></span>
          <ChevronDown size={15} className="muted-icon" />
        </button>

        <div className="nav-label">WORKSPACE</div>
        <nav className="nav-list">
          {views.map(({ id, label, icon: Icon }) => (
            <a key={id} href={`#/${id}`} className={`nav-item ${activeView === id ? 'active' : ''}`}
              aria-current={activeView === id ? 'page' : undefined} onClick={() => navigate(id)}>
              <Icon size={17} strokeWidth={1.8} /><span>{label}</span>
              {id === 'fixes' && <span className="nav-count">0</span>}
            </a>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <div className="usage-card">
            <div className="usage-icon"><Sparkles size={15} /></div>
            <strong>Your code, understood.</strong>
            <p>Connect a repository to explore its architecture and get answers grounded in your code.</p>
            <button className="text-action" onClick={() => navigate('overview')}>Get started <ArrowRight size={14} /></button>
          </div>
          <a href="#/settings" className="nav-item settings-link" onClick={(e) => e.preventDefault()}><Settings2 size={17} /><span>Settings</span></a>
          <div className="profile-row"><div className="profile-avatar">JD</div><div className="profile-copy"><strong>Developer</strong><small>Local workspace</small></div><CircleHelp size={17} className="muted-icon" /></div>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="breadcrumbs"><span>Workspace</span><span className="crumb-slash">/</span><strong>{views.find((view) => view.id === activeView)?.label}</strong></div>
          <div className="topbar-actions"><button className="icon-button" aria-label="Search"><Search size={17} /></button><span className="topbar-divider" /><button className="help-button"><CircleHelp size={16} /> Help</button><div className="top-avatar">JD</div></div>
        </header>
        {activeView === 'overview' ? <Overview onNavigate={navigate} /> : activeView === 'map' ? <DnaMap repositoryId={repositoryId} onRepositoryConnected={connectRepository} /> : <AssistantPage view={activeView} repositoryId={repositoryId} onNavigate={navigate} />}
      </main>
    </div>
  )
}

function Overview({ onNavigate }: { onNavigate: (view: View) => void }) {
  return (
    <div className="page-content">
      <div className="page-heading"><div><div className="eyebrow"><span className="status-dot" /> YOUR DEVELOPER WORKSPACE</div><h1>Good morning<span className="heading-period">.</span></h1><p className="page-subtitle">A clearer picture of your code starts here.</p></div><button className="primary-button" onClick={() => onNavigate('map')}><Plus size={17} /> Connect repository</button></div>

      <section className="welcome-panel">
        <div className="welcome-copy"><div className="welcome-kicker"><Sparkles size={14} /> CODE INTELLIGENCE, IN ONE PLACE</div><h2>Get to know your codebase<br />like you built it yourself.</h2><p>Map how everything connects, ask questions in plain English, and track down bugs with evidence from your code.</p><button className="welcome-button" onClick={() => onNavigate('map')}><Upload size={16} /> Connect your first repository <ArrowRight size={16} /></button><div className="privacy-note"><ShieldCheck size={14} /> Your code stays yours. Always.</div></div>
        <div className="welcome-art" aria-hidden="true"><div className="orbit orbit-one" /><div className="orbit orbit-two" /><div className="orbit orbit-three" /><div className="art-core"><Bot size={32} /></div><div className="art-node node-a"><GitBranch size={15} /></div><div className="art-node node-b"><Boxes size={15} /></div><div className="art-node node-c"><Bug size={15} /></div><div className="art-node node-d"><MessageSquareText size={15} /></div><span className="connection connection-a" /><span className="connection connection-b" /><span className="connection connection-c" /><span className="connection connection-d" /></div>
        <div className="panel-grain" />
      </section>

      <div className="section-heading"><div><h2>Your toolkit</h2><p>Everything you need to make a new codebase feel familiar.</p></div><span className="demo-tag"><span /> READY WHEN YOU ARE</span></div>
      <section className="tool-grid" aria-label="CodeSense tools">
        <ToolCard number="01" icon={<Waypoints size={18} />} title="Codebase DNA map" description="See how files, functions, and dependencies connect." detail="INTERACTIVE GRAPH" tone="purple" onClick={() => onNavigate('map')} />
        <ToolCard number="02" icon={<MessageSquareText size={18} />} title="Ask your code" description="Get answers with source files and line references." detail="GROUNDED ANSWERS" tone="blue" onClick={() => onNavigate('ask')} />
        <ToolCard number="03" icon={<Bug size={18} />} title="Bug detective" description="Follow an error across files to find its likely cause." detail="TRACE WITH EVIDENCE" tone="amber" onClick={() => onNavigate('bugs')} />
        <ToolCard number="04" icon={<GitPullRequest size={18} />} title="Fix review" description="Review proposed diffs and inspect real test results." detail="REVIEW & VERIFY" tone="green" onClick={() => onNavigate('fixes')} />
      </section>

      <section className="activity-panel"><div className="activity-header"><div className="activity-title"><Activity size={17} /><h2>Recent activity</h2></div><button className="subtle-button" disabled>View history <ArrowRight size={14} /></button></div><div className="empty-activity"><div className="empty-icon"><Layers3 size={19} /></div><div><strong>Your workspace is ready for its first repo.</strong><p>Once connected, your recent maps, questions, and investigations will show up here.</p></div><span className="empty-state-label">NO ACTIVITY YET</span></div></section>

      <footer className="page-footer"><span>CODE SENSE AI <span className="footer-dot">·</span> BUILT FOR THE CURIOUS</span><span>Understand more. Guess less.</span></footer>
    </div>
  )
}

function ToolCard({ number, icon, title, description, detail, tone, onClick }: { number: string; icon: React.ReactNode; title: string; description: string; detail: string; tone: string; onClick: () => void }) {
  return <button className="tool-card" onClick={onClick}><div className="tool-top"><span className={`tool-icon ${tone}`}>{icon}</span><span className="tool-number">{number}</span></div><h3>{title}</h3><p>{description}</p><div className="tool-bottom"><span>{detail}</span><ArrowUpRight size={15} /></div></button>
}

function DnaMap({ repositoryId, onRepositoryConnected }: { repositoryId: string; onRepositoryConnected: (id: string) => void }) {
  const [map, setMap] = useState<RepositoryMap | null>(null)
  const [isLoading, setIsLoading] = useState(Boolean(repositoryId))
  const [isUploading, setIsUploading] = useState(false)
  const [error, setError] = useState('')
  const [reloadCount, setReloadCount] = useState(0)

  useEffect(() => {
    if (!repositoryId) {
      setMap(null)
      setIsLoading(false)
      return
    }

    const controller = new AbortController()
    setIsLoading(true)
    setError('')
    fetch(`/repositories/${encodeURIComponent(repositoryId)}/map`, { signal: controller.signal })
      .then(async (response) => {
        const payload = await response.json() as RepositoryMap | ApiError
        if (!response.ok) throw new Error((payload as ApiError).error?.message ?? 'Unable to load the Codebase DNA Map.')
        return payload as RepositoryMap
      })
      .then(setMap)
      .catch((requestError: Error) => {
        if (requestError.name !== 'AbortError') setError(requestError.message)
      })
      .finally(() => {
        if (!controller.signal.aborted) setIsLoading(false)
      })
    return () => controller.abort()
  }, [repositoryId, reloadCount])

  const uploadRepository = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return

    setIsUploading(true)
    setError('')
    try {
      const formData = new FormData()
      formData.append('file', file)
      const response = await fetch('/repositories', { method: 'POST', body: formData })
      const payload = await response.json() as { repository_id?: string } & ApiError
      if (!response.ok || !payload.repository_id) {
        throw new Error(payload.error?.message ?? 'Unable to upload this ZIP archive.')
      }
      onRepositoryConnected(payload.repository_id)
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : 'Unable to upload this ZIP archive.')
    } finally {
      setIsUploading(false)
    }
  }

  return <div className="page-content map-page">
    <div className="page-heading"><div><div className="eyebrow"><span className="status-dot" /> CODEBASE DNA</div><h1>Codebase map<span className="heading-period">.</span></h1><p className="page-subtitle">A deterministic view of your uploaded repository structure.</p></div><label className="primary-button upload-map-button"><Upload size={17} /> {isUploading ? 'Uploading…' : 'Upload ZIP'}<input type="file" accept=".zip,application/zip" onChange={uploadRepository} disabled={isUploading} /></label></div>

    {error && <section className="map-state map-error" role="alert"><strong>Could not load the map.</strong><p>{error}</p><button className="secondary-button" onClick={() => setReloadCount((count) => count + 1)} disabled={!repositoryId || isLoading}>Try again</button></section>}
    {isLoading && <section className="map-state"><Waypoints size={25} /><strong>Mapping your repository…</strong><p>Reading the already-uploaded file structure.</p></section>}
    {!isLoading && !error && !repositoryId && <section className="map-state"><Upload size={25} /><strong>Upload a repository ZIP to begin.</strong><p>The map will show its folders, files, and detected languages.</p></section>}
    {!isLoading && !error && map && map.summary.total_files === 0 && <section className="map-state"><Boxes size={25} /><strong>This repository is empty.</strong><p>Upload a ZIP containing files to see its Codebase DNA Map.</p></section>}
    {!isLoading && !error && map && map.summary.total_files > 0 && <section className="map-results">
      <div className="map-summary" aria-label="Repository summary"><div><span>FILES</span><strong>{map.summary.total_files}</strong></div><div><span>FOLDERS</span><strong>{map.summary.total_folders}</strong></div><div className="language-summary"><span>LANGUAGES</span><div>{map.summary.languages.map((language) => <span className="language-chip" key={language.name}>{language.name} <b>{language.file_count}</b></span>)}</div></div></div>
      <section className="tree-panel"><div className="tree-heading"><div><span className="eyebrow"><span className="status-dot" /> STRUCTURE</span><h2>{map.repository_id}</h2></div><button className="secondary-button" onClick={() => setReloadCount((count) => count + 1)}>Refresh</button></div><div className="file-tree">{map.structure.map((node) => <TreeNode key={`${node.type}:${node.path}`} node={node} />)}</div></section>
    </section>}
  </div>
}

function TreeNode({ node }: { node: MapNode }) {
  if (node.type === 'file') return <div className="tree-node tree-file"><span className="tree-mark">•</span><span>{node.path.split('/').at(-1)}</span><small>{node.language}</small></div>
  return <details className="tree-directory" open><summary><ChevronDown size={15} /><span>{node.path.split('/').at(-1)}</span></summary><div className="tree-children">{node.children.map((child) => <TreeNode key={`${child.type}:${child.path}`} node={child} />)}</div></details>
}

type AskResult = { answer: string; sources: { path: string; start_line: number; end_line: number }[] }
type ReviewResult = { summary: string; findings: { severity: string; title: string; description: string; suggested_fix: string; sources: { path: string; start_line: number; end_line: number }[] }[] }

function AssistantPage({ view, repositoryId, onNavigate }: { view: View; repositoryId: string; onNavigate: (view: View) => void }) {
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [answer, setAnswer] = useState<AskResult | null>(null)
  const [review, setReview] = useState<ReviewResult | null>(null)
  const isAsk = view === 'ask'
  const isBugs = view === 'bugs'
  const title = isAsk ? 'Ask your code' : isBugs ? 'Bug detective' : 'Fix review'
  const label = isAsk ? 'What do you want to know?' : isBugs ? 'What behavior or error should I investigate?' : 'What part of the code should I review?'
  const placeholder = isAsk ? 'Where is authentication handled?' : isBugs ? 'Why might token parsing fail for an empty value?' : 'Review the authentication flow for correctness issues'

  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!repositoryId) return
    setBusy(true); setError(''); setAnswer(null); setReview(null)
    try {
      const response = await fetch(`/repositories/${encodeURIComponent(repositoryId)}/${isAsk ? 'ask' : 'review'}`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(isAsk ? { question: input } : { focus: input }),
      })
      const payload = await response.json() as AskResult | ReviewResult | ApiError
      if (!response.ok) throw new Error((payload as ApiError).error?.message ?? `Request failed (${response.status}).`)
      if (isAsk) setAnswer(payload as AskResult)
      else setReview(payload as ReviewResult)
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : 'Could not contact the CodeSense API.')
    } finally { setBusy(false) }
  }

  return <div className="page-content assistant-page">
    <div className="page-heading"><div><div className="eyebrow"><span className="status-dot" /> {isAsk ? 'REPOSITORY Q&A' : isBugs ? 'BUG INVESTIGATION' : 'CODE REVIEW'}</div><h1>{title}<span className="heading-period">.</span></h1><p className="page-subtitle">{isAsk ? 'Ask a question and get an answer grounded in repository snippets.' : 'Get evidence-based findings with source file and line references.'}</p></div></div>
    {!repositoryId ? <section className="map-state"><Upload size={25} /><strong>Connect a repository first.</strong><p>Upload a ZIP in Codebase map to use this feature.</p><button className="secondary-button" onClick={() => onNavigate('map')}>Open Codebase map</button></section> : <>
      {view === 'fixes' && <p className="assistant-note">MVP limitation: this endpoint reviews repository code by focus. It does not yet accept a proposed diff or test results.</p>}
      <form className="assistant-form" onSubmit={submit}><label htmlFor="assistant-input">{label}</label><textarea id="assistant-input" value={input} onChange={(event) => setInput(event.target.value)} placeholder={placeholder} maxLength={isAsk ? 1000 : 500} required rows={4} /><div className="assistant-form-footer"><span>{isAsk ? 'Answers include source references.' : 'Findings are limited to evidence in matching code snippets.'}</span><button className="primary-button" type="submit" disabled={busy || !input.trim()}>{busy ? 'Working…' : isAsk ? 'Ask question' : isBugs ? 'Investigate' : 'Review code'} <ArrowRight size={15} /></button></div></form>
      {error && <section className="map-state map-error assistant-error" role="alert"><strong>Request failed.</strong><p>{error}</p>{error.toLowerCase().includes('llm') && <p>AI responses need the backend LLM_API_KEY and LLM_MODEL settings.</p>}</section>}
      {answer && <section className="assistant-result"><h2>Answer</h2><p>{answer.answer}</p><References sources={answer.sources} /></section>}
      {review && <section className="assistant-result"><h2>Review</h2><p>{review.summary}</p>{review.findings.length === 0 ? <p>No supported issues found in the matching snippets.</p> : review.findings.map((finding, index) => <article className="review-finding" key={`${finding.title}-${index}`}><div className="finding-title"><span className={`severity severity-${finding.severity}`}>{finding.severity}</span><strong>{finding.title}</strong></div><p>{finding.description}</p><p><strong>Suggested fix:</strong> {finding.suggested_fix}</p><References sources={finding.sources} /></article>)}</section>}
    </>}
  </div>
}

function References({ sources }: { sources: { path: string; start_line: number; end_line: number }[] }) {
  if (sources.length === 0) return <p className="assistant-muted">No source references returned.</p>
  return <div className="assistant-sources"><strong>Sources</strong>{sources.map((source, index) => <code key={`${source.path}-${source.start_line}-${index}`}>{source.path}:{source.start_line}{source.end_line !== source.start_line ? `–${source.end_line}` : ''}</code>)}</div>
}

export default App
