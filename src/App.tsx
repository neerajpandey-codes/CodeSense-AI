import { useEffect, useState } from 'react'
import {
  Activity, ArrowDownRight, ArrowRight, ArrowUpRight, Bot, Boxes, Bug,
  ChevronDown, CircleHelp, Command, GitBranch, GitPullRequest, Layers3,
  MessageSquareText, Plus, Search, Settings2, ShieldCheck, Sparkles,
  Upload, Waypoints,
} from 'lucide-react'

type View = 'overview' | 'map' | 'ask' | 'bugs' | 'fixes'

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

  useEffect(() => {
    const onHashChange = () => setActiveView(readView())
    window.addEventListener('hashchange', onHashChange)
    return () => window.removeEventListener('hashchange', onHashChange)
  }, [])

  const navigate = (view: View) => {
    window.location.hash = `/${view}`
    setActiveView(view)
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
          <span className="repo-copy"><strong>Your workspace</strong><small>No repository connected</small></span>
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
        {activeView === 'overview' ? <Overview onNavigate={navigate} /> : <ComingSoon view={activeView} onNavigate={navigate} />}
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

function ComingSoon({ view, onNavigate }: { view: View; onNavigate: (view: View) => void }) {
  const titles: Record<View, string> = { overview: 'Overview', map: 'Codebase map', ask: 'Ask your code', bugs: 'Bug detective', fixes: 'Fix review' }
  const icons: Record<View, React.ReactNode> = { overview: <Layers3 />, map: <Waypoints />, ask: <MessageSquareText />, bugs: <Bug />, fixes: <GitPullRequest /> }
  return <div className="placeholder-page"><div className="placeholder-icon">{icons[view]}</div><div className="eyebrow"><span className="status-dot" /> WORKSPACE SETUP</div><h1>{titles[view]}</h1><p>This workspace is ready to connect to a repository. Connect a repo to get started; no repository data is available yet.</p><button className="primary-button" onClick={() => onNavigate('overview')}><ArrowDownRight size={16} /> Back to overview</button><span className="placeholder-note">No repository connected · No analysis has been run</span></div>
}

export default App
