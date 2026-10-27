import { useEffect, useState } from 'react'

export default function App() {
  const [health, setHealth] = useState({ state: 'checking', detail: 'Connecting to API…' })

  useEffect(() => {
    const controller = new AbortController()

    fetch('/api/health', { signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error(`API returned ${response.status}`)
        return response.json()
      })
      .then((data) => setHealth({ state: 'online', detail: data.service }))
      .catch((error) => {
        if (error.name !== 'AbortError') {
          setHealth({ state: 'offline', detail: 'Start the FastAPI server to connect.' })
        }
      })

    return () => controller.abort()
  }, [])

  return (
    <main className="min-h-screen px-6 py-8 text-slate-100 sm:px-10 lg:px-16">
      <header className="mx-auto flex max-w-6xl items-center justify-between">
        <a className="flex items-center gap-3 font-semibold tracking-tight" href="/">
          <span className="grid size-9 place-items-center rounded-xl bg-cyan-300 text-sm font-black text-slate-950">C</span>
          <span className="text-lg">CodeSense<span className="text-cyan-300">.</span></span>
        </a>
        <span className={`status-pill ${health.state}`}>
          <span className="size-2 rounded-full bg-current" />
          API {health.state}
        </span>
      </header>

      <section className="mx-auto grid max-w-6xl gap-14 py-24 md:grid-cols-[1.1fr_0.9fr] md:items-center md:py-32">
        <div>
          <p className="mb-5 text-xs font-semibold uppercase tracking-[0.24em] text-cyan-300">Your codebase, understood</p>
          <h1 className="max-w-2xl text-5xl font-semibold leading-[1.08] tracking-tight sm:text-6xl">
            Make sense of <span className="text-cyan-300">any codebase.</span>
          </h1>
          <p className="mt-6 max-w-xl text-lg leading-8 text-slate-400">
            CodeSense is your AI-powered companion for exploring projects and getting thoughtful code reviews.
          </p>
          <div className="mt-9 flex flex-wrap gap-3">
            <button className="rounded-xl bg-cyan-300 px-5 py-3 text-sm font-semibold text-slate-950 transition hover:bg-cyan-200" type="button">
              Get started <span aria-hidden="true">→</span>
            </button>
            <a className="rounded-xl border border-slate-700 px-5 py-3 text-sm font-medium text-slate-300 transition hover:border-slate-500 hover:text-white" href="http://127.0.0.1:8000/docs" target="_blank" rel="noreferrer">
              Explore API
            </a>
          </div>
        </div>

        <div className="code-card">
          <div className="flex items-center justify-between border-b border-white/10 px-5 py-4">
            <div className="flex gap-2" aria-hidden="true"><span className="size-2.5 rounded-full bg-rose-400/80" /><span className="size-2.5 rounded-full bg-amber-300/80" /><span className="size-2.5 rounded-full bg-emerald-300/80" /></div>
            <span className="font-mono text-xs text-slate-500">review.py</span>
            <span className="text-xs text-slate-500">Python</span>
          </div>
          <div className="space-y-3 px-6 py-7 font-mono text-sm leading-6">
            <p><span className="text-fuchsia-300">def</span> <span className="text-cyan-200">review_changes</span>(diff):</p>
            <p className="pl-5 text-slate-500"># A little more context goes a long way</p>
            <p className="pl-5"><span className="text-fuchsia-300">return</span> codebase.<span className="text-cyan-200">understand</span>(diff)</p>
            <div className="mt-6 rounded-lg border border-cyan-300/20 bg-cyan-300/5 p-4 font-sans">
              <p className="text-xs font-semibold uppercase tracking-wider text-cyan-300">CodeSense insight</p>
              <p className="mt-2 text-sm leading-6 text-slate-300">Start by understanding the change in the context of the project.</p>
            </div>
          </div>
        </div>
      </section>

      <footer className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 border-t border-white/10 py-5 text-xs text-slate-500">
        <span>Built for the 3-day hackathon</span>
        <span>{health.detail}</span>
      </footer>
    </main>
  )
}
