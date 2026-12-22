import { useEffect, useState } from 'react'
import FlowMap, { type FlowEdge, type FlowGroup, type FlowNode } from './FlowMap'
import {
  Activity, ArrowRight, ArrowUpRight, Bot, Boxes, Bug,
  ChevronDown, CircleHelp, Command, GitBranch, GitPullRequest, Layers3,
  MessageSquareText, Plus, Search, Settings2, ShieldCheck, Sparkles,
  Waypoints,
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
  nodes?: FlowNode[]
  edges?: FlowEdge[]
  groups?: FlowGroup[]
}

type ApiError = { error?: { message?: string }; detail?: string }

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
  const [repositoryLabel, setRepositoryLabel] = useState(
    () => window.localStorage.getItem('codesense.repositoryLabel') ?? '',
  )
  const [profileName, setProfileName] = useState(
    () => window.localStorage.getItem('codesense.profileName') ?? 'Developer',
  )
  const [nameDraft, setNameDraft] = useState(profileName)
  const [workspaceOpen, setWorkspaceOpen] = useState(false)
  const [profileOpen, setProfileOpen] = useState(false)
  const [helpOpen, setHelpOpen] = useState(false)
  const initials = profileName.trim().split(/\s+/).slice(0, 2).map((part) => part[0]?.toUpperCase()).join('') || 'D' 

  useEffect(() => {
    const onHashChange = () => setActiveView(readView())
    window.addEventListener('hashchange', onHashChange)
    return () => window.removeEventListener('hashchange', onHashChange)
  }, [])

  const navigate = (view: View) => {
    window.location.hash = `/${view}`
    setActiveView(view)
    setWorkspaceOpen(false)
    setProfileOpen(false)
    setHelpOpen(false)
  }

  const connectRepository = (id: string, label = '') => {
    window.localStorage.setItem('codesense.repositoryId', id)
    window.localStorage.setItem('codesense.repositoryLabel', label)
    setRepositoryId(id)
    setRepositoryLabel(label)
  }

  const disconnectRepository = () => {
    window.localStorage.removeItem('codesense.repositoryId')
    window.localStorage.removeItem('codesense.repositoryLabel')
    setRepositoryId('')
    setRepositoryLabel('')
    setWorkspaceOpen(false)
    navigate('map')
  }

  const saveProfileName = () => {
    const name = nameDraft.trim() || 'Developer'
    window.localStorage.setItem('codesense.profileName', name)
    setProfileName(name)
    setNameDraft(name)
    setProfileOpen(false)
  }

  return (
    <div className="app-shell">
      <aside className="sidebar" aria-label="Main navigation">
        <a className="brand" href="#/overview" onClick={() => navigate('overview')}>
          <span className="brand-mark"><Bot size={20} strokeWidth={2.2} /></span>
          <span>codesense<span className="brand-ai">.ai</span></span>
        </a>

        <div className="menu-anchor">
          <button className="repo-switcher" aria-label="Workspace menu" aria-expanded={workspaceOpen} onClick={() => { setWorkspaceOpen(!workspaceOpen); setProfileOpen(false) }}>
            <span className="repo-avatar"><Command size={15} /></span>
            <span className="repo-copy"><strong>{repositoryLabel || 'Your workspace'}</strong><small>{repositoryId ? 'Repository connected' : 'No repository connected'}</small></span>
            <ChevronDown size={15} className="muted-icon" />
          </button>
          {workspaceOpen && <div className="dropdown-menu" role="menu">
            {repositoryId ? <>
              <div className="menu-note">{repositoryLabel || 'Connected repository'}</div>
              <button onClick={() => navigate('map')}>Import another repository</button>
              <button className="menu-danger" onClick={disconnectRepository}>Disconnect repository</button>
            </> : <button onClick={() => navigate('map')}>Connect a GitHub repository</button>}
          </div>}
        </div>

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
          <button className="nav-item settings-link" onClick={() => { setProfileOpen(!profileOpen); setWorkspaceOpen(false) }}><Settings2 size={17} /><span>Settings</span></button>
          <div className="menu-anchor">
            {profileOpen && <div className="dropdown-menu profile-menu" role="menu">
              <label htmlFor="profile-name">Your name</label>
              <input id="profile-name" value={nameDraft} onChange={(event) => setNameDraft(event.target.value)} maxLength={40} placeholder="Your name" />
              <button className="menu-save" onClick={saveProfileName}>Save profile</button>
              <div className="menu-note">No account needed. Your profile and connected repository are saved only on this device.</div>
            </div>}
            <button className="profile-row" onClick={() => { setProfileOpen(!profileOpen); setWorkspaceOpen(false) }} aria-expanded={profileOpen}>
              <div className="profile-avatar">{initials}</div>
              <div className="profile-copy"><strong>{profileName}</strong><small>{repositoryId ? 'Repository connected' : 'No repository yet'}</small></div>
              <ChevronDown size={15} className="muted-icon" />
            </button>
          </div>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="breadcrumbs"><span>Workspace</span><span className="crumb-slash">/</span><strong>{views.find((view) => view.id === activeView)?.label}</strong></div>
          <div className="topbar-actions">
            <button className="icon-button" aria-label="Ask your code" title="Ask your code" onClick={() => navigate('ask')}><Search size={17} /></button>
            <span className="topbar-divider" />
            <div className="menu-anchor">
              <button className="help-button" aria-expanded={helpOpen} onClick={() => setHelpOpen(!helpOpen)}><CircleHelp size={16} /> Help</button>
              {helpOpen && <div className="dropdown-menu help-menu" role="menu">
                <div className="menu-note"><strong>How CodeSense works</strong></div>
                <div className="menu-note">1. Paste a public GitHub repository link in Codebase map.</div>
                <div className="menu-note">2. Ask questions, investigate bugs, or review code.</div>
                <div className="menu-note">3. Every answer cites the source file and lines.</div>
              </div>}
            </div>
            <div className="top-avatar" title={profileName}>{initials}</div>
          </div>
        </header>
        {activeView === 'overview' ? <Overview onNavigate={navigate} /> : activeView === 'map' ? <DnaMap repositoryId={repositoryId} repositoryLabel={repositoryLabel} onRepositoryConnected={connectRepository} /> : <AssistantPage key={activeView} view={activeView} repositoryId={repositoryId} onNavigate={navigate} />}
      </main>
    </div>
  )
}

function Overview({ onNavigate }: { onNavigate: (view: View) => void }) {
  const hour = new Date().getHours()
  const greeting = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening'
  return (
    <div className="page-content">
      <div className="page-heading"><div><div className="eyebrow"><span className="status-dot" /> YOUR DEVELOPER WORKSPACE</div><h1>{greeting}<span className="heading-period">.</span></h1><p className="page-subtitle">A clearer picture of your code starts here.</p></div><button className="primary-button" onClick={() => onNavigate('map')}><Plus size={17} /> Connect repository</button></div>

      <section className="welcome-panel">
        <div className="welcome-copy"><div className="welcome-kicker"><Sparkles size={14} /> CODE INTELLIGENCE, IN ONE PLACE</div><h2>Get to know your codebase<br />like you built it yourself.</h2><p>Map how everything connects, ask questions in plain English, and track down bugs with evidence from your code.</p><button className="welcome-button" onClick={() => onNavigate('map')}><GitBranch size={16} /> Connect your first repository <ArrowRight size={16} /></button><div className="privacy-note"><ShieldCheck size={14} /> Your code stays yours. Always.</div></div>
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

function DnaMap({ repositoryId, repositoryLabel, onRepositoryConnected }: { repositoryId: string; repositoryLabel: string; onRepositoryConnected: (id: string, label?: string) => void }) {
  const [map, setMap] = useState<RepositoryMap | null>(null)
  const [isLoading, setIsLoading] = useState(Boolean(repositoryId))
  const [isImporting, setIsImporting] = useState(false)
  const [githubUrl, setGithubUrl] = useState('')
  const [error, setError] = useState('')
  const [reloadCount, setReloadCount] = useState(0)
  const [mapTab, setMapTab] = useState<'flow' | 'tree'>('flow')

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

  const importGithubRepository = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const url = githubUrl.trim()
    if (!url) return

    setIsImporting(true)
    setError('')
    try {
      const response = await fetch('/repositories/github', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url }),
      })
      const payload = await response.json() as { repository_id?: string; filename?: string; source_url?: string } & ApiError
      if (!response.ok || !payload.repository_id) {
        throw new Error(payload.error?.message ?? payload.detail ?? 'Unable to import this GitHub repository.')
      }
      setGithubUrl('')
      onRepositoryConnected(payload.repository_id, payload.filename || payload.source_url || '')
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : 'Unable to import this GitHub repository.')
    } finally {
      setIsImporting(false)
    }
  }

  return <div className="page-content map-page">
    <div className="page-heading"><div><div className="eyebrow"><span className="status-dot" /> CODEBASE DNA</div><h1>Codebase map<span className="heading-period">.</span></h1><p className="page-subtitle">Paste a public GitHub repository link to map its structure.</p></div></div>

    <form className="connect-panel" onSubmit={importGithubRepository}>
      <label htmlFor="github-url"><GitBranch size={15} /> Import a public GitHub repository</label>
      <div className="connect-row">
        <input id="github-url" type="url" inputMode="url" placeholder="https://github.com/owner/repository" value={githubUrl} onChange={(event) => setGithubUrl(event.target.value)} disabled={isImporting} required />
        <button className="primary-button" type="submit" disabled={isImporting || !githubUrl.trim()}>{isImporting ? 'Importing…' : 'Import repo'} <ArrowRight size={15} /></button>
      </div>
      <p>Public repositories only. Dependencies and secret files such as node_modules, .venv and .env are excluded automatically.</p>
    </form>

    {error && <section className="map-state map-error" role="alert"><strong>Something went wrong.</strong><p>{error}</p><button className="secondary-button" onClick={() => setReloadCount((count) => count + 1)} disabled={!repositoryId || isLoading}>Try again</button></section>}
    {isLoading && <section className="map-state"><Waypoints size={25} /><strong>Mapping your repository…</strong><p>Reading the imported file structure.</p></section>}
    {!isLoading && !error && !repositoryId && <section className="map-state"><GitBranch size={25} /><strong>Import a GitHub repository to begin.</strong><p>The map will show its folders, files, and detected languages.</p></section>}
    {!isLoading && !error && map && map.summary.total_files === 0 && <section className="map-state"><Boxes size={25} /><strong>This repository is empty.</strong><p>Import a repository with files to see its Codebase DNA Map.</p></section>}
    {!isLoading && !error && map && map.summary.total_files > 0 && <section className="map-results">
      <div className="map-summary" aria-label="Repository summary"><div><span>FILES</span><strong>{map.summary.total_files}</strong></div><div><span>FOLDERS</span><strong>{map.summary.total_folders}</strong></div><div className="language-summary"><span>LANGUAGES</span><div>{map.summary.languages.map((language) => <span className="language-chip" key={language.name}>{language.name} <b>{language.file_count}</b></span>)}</div></div></div>
      <section className="tree-panel"><div className="tree-heading"><div><span className="eyebrow"><span className="status-dot" /> {mapTab === 'flow' ? 'INTERACTIVE GRAPH' : 'STRUCTURE'}</span><h2>{repositoryLabel || 'Repository structure'}</h2></div><div className="map-panel-actions"><div className="flowmap-toggle" role="group" aria-label="Map view"><button type="button" className={mapTab === 'flow' ? 'active' : ''} onClick={() => setMapTab('flow')}>Flowchart</button><button type="button" className={mapTab === 'tree' ? 'active' : ''} onClick={() => setMapTab('tree')}>File tree</button></div><button className="secondary-button" onClick={() => setReloadCount((count) => count + 1)}>Refresh</button></div></div>{mapTab === 'flow' && map.nodes && map.nodes.length > 0 ? <FlowMap nodes={map.nodes} edges={map.edges ?? []} groups={map.groups ?? []} /> : <div className="file-tree">{map.structure.map((node) => <TreeNode key={`${node.type}:${node.path}`} node={node} />)}</div>}</section>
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
    {!repositoryId ? <section className="map-state"><GitBranch size={25} /><strong>Connect a repository first.</strong><p>Import a public GitHub repository in Codebase map to use this feature.</p><button className="secondary-button" onClick={() => onNavigate('map')}>Open Codebase map</button></section> : <>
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
