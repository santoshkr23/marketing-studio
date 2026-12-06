'use client';

import {useEffect, useState} from 'react';

export function Editorial({profile, languages, request, act, busy}) {
  const [form, setForm] = useState({kind: 'blog', locale: languages[0] || '', title: '', body: '', brief: '', source: ''});
  const [drafts, setDrafts] = useState([]);
  const set = (name, value) => setForm(item => ({...item, [name]: value}));
  const refresh = async () => setDrafts(await request(`/drafts?profile=${profile}`));
  useEffect(() => {
    let active = true;
    request(`/drafts?profile=${profile}`).then(rows => {if (active) setDrafts(rows);}).catch(() => {});
    return () => {active = false;};
  }, [profile, request]);
  return <div className="create-grid">
    <form className="card editor" onSubmit={event => {
      event.preventDefault();
      act(async () => {
        const {kind, locale, title, body} = form;
        await request('/drafts', {profile, kind, locale, title, body});
        await refresh();
      }, 'Draft saved for review.');
    }}>
      <h2>Editorial draft</h2>
      <div className="two">
        <label>Type<select aria-label="Type" value={form.kind} onChange={e => set('kind', e.target.value)}>
          <option value="blog">Blog article</option><option value="community">Community post</option>
          <option value="outreach">Backlink outreach email</option></select></label>
        <label>Language code<input required maxLength={35} value={form.locale} onChange={e => set('locale', e.target.value)} placeholder="es"/></label>
      </div>
      <label>Brief<textarea rows={2} maxLength={3000} value={form.brief} onChange={e => set('brief', e.target.value)} placeholder="Audience, topic, and community rules or recipient context"/></label>
      <label>Source text for localization<textarea rows={2} maxLength={10000} value={form.source} onChange={e => set('source', e.target.value)}/></label>
      <button type="button" disabled={busy || form.brief.length < 5 || !form.locale} onClick={() => act(async () => {
        const {kind, locale, brief, source} = form;
        const result = await request('/generate', {profile, kind, locale, brief, source});
        setForm(item => ({...item, title: result.title, body: result.body}));
      }, 'Draft generated. Review and edit it before saving.')}>Generate draft</button>
      <label>Title<input required maxLength={90} value={form.title} onChange={e => set('title', e.target.value)}/></label>
      <label>Draft<textarea required maxLength={18000} rows={12} value={form.body} onChange={e => set('body', e.target.value)}/></label>
      <button className="primary" disabled={busy}>Save for review</button>
    </form>
    <section className="card panel"><h2>Review queue</h2>
      {!drafts.length && <p>Saved drafts appear here.</p>}
      {drafts.map(item => <details className="draft" key={item.id}><summary>{item.title} · {item.locale} · {item.kind}</summary>
        <pre>{item.body}</pre>
        {item.approved_at ? <a className="button" href={`/api/drafts/${item.id}/export`}>Export approved draft</a> :
          <button className="primary" disabled={busy} onClick={() => act(async () => {
            await request(`/drafts/${item.id}/approve`, {}); await refresh();
          }, 'Draft approved for manual use.')}>Approve draft</button>}
      </details>)}
    </section>
  </div>;
}

export function Research({profile, tools, request, act, busy}) {
  const [slug, setSlug] = useState('');
  const [locale, setLocale] = useState('');
  const [query, setQuery] = useState('');
  const [country, setCountry] = useState('US');
  const [audit, setAudit] = useState(null);
  const [results, setResults] = useState(null);
  const tool = tools.find(item => item.slug === slug);
  return <div className="create-grid">
    <form className="card editor" onSubmit={e => {
      e.preventDefault();
      act(async () => setResults(await request('/research', {profile, query, country})), 'Search results loaded.');
    }}>
      <h2>Keyword, competitor and backlink research</h2>
      <label>Search query<input required minLength={3} maxLength={200} value={query} onChange={e => setQuery(e.target.value)} placeholder="e.g. jpg to pdf on android"/></label>
      <label>Search market<input required pattern="[A-Z]{2}" value={country} maxLength={2} onChange={e => setCountry(e.target.value.toUpperCase())}/></label>
      <button className="primary" disabled={busy}>Search web</button>
      {results?.sources.map((result, index) => <div key={index}>
        <a href={result.url} target="_blank" rel="noreferrer">{result.title || result.url}</a><p>{result.description}</p>
      </div>)}
      {results?.sources.length === 0 && <p>No results returned.</p>}
    </form>
    <form className="card editor" onSubmit={e => {
      e.preventDefault();
      act(async () => setAudit(await request('/audit', {profile, slug, locale})), 'Page audit complete.');
    }}>
      <h2>Technical SEO audit</h2>
      <label>Website page<select aria-label="Website page" required value={slug} onChange={e => {setSlug(e.target.value); setLocale('');}}>
        <option value="">Choose a page</option>{tools.map(tool => <option key={tool.slug} value={tool.slug}>{tool.name}</option>)}
      </select></label>
      <label>Language<select aria-label="Language" required value={locale} onChange={e => setLocale(e.target.value)}>
        <option value="">Choose a language</option>{Object.keys(tool?.variants || {}).sort().map(lang => <option key={lang}>{lang}</option>)}
      </select></label>
      <button className="primary" disabled={busy || !tools.length}>Audit page</button>
      {audit && <>
        <p>{audit.url}</p>
        {audit.findings.length ? <ul>{audit.findings.map(finding => <li key={finding}>{finding}</li>)}</ul> : <p>No issues flagged by these checks.</p>}
        <details className="draft"><summary>Page metadata</summary><pre>{JSON.stringify(audit.metadata, null, 2)}</pre></details>
      </>}
    </form>
  </div>;
}

function SearchConsoleImport({profile, request, act, busy}) {
  const [imports, setImports] = useState([]);
  const [file, setFile] = useState(null);
  const [loadError, setLoadError] = useState('');
  useEffect(() => {
    let active = true;
    request(`/search-imports?profile=${encodeURIComponent(profile)}`)
      .then(rows => {if (active) setImports(rows);})
      .catch(error => {if (active) setLoadError(error.message);});
    return () => {active = false;};
  }, [profile, request]);
  return <section className="draft">
    <h2>Import Search Console data</h2>
    <p>Extract Queries.csv or Pages.csv from your Google export. The agent uses uploaded data on its next scheduled run.</p>
    <form className="actions" onSubmit={event => {
      event.preventDefault();
      if (!file) return;
      act(async () => {
        if (file.size > 1_000_000) throw new Error('Upload a CSV of at most 1 MB.');
        const result = await request('/search-imports', {profile, csv: await file.text()});
        setImports(items => [...items.filter(item => item.kind !== result.kind), result]);
        setLoadError('');
      }, 'Search Console data imported.');
    }}>
      <label>Search Console CSV<input type="file" accept=".csv,text/csv" onChange={event => setFile(event.target.files?.[0] || null)} /></label>
      <button className="primary" disabled={busy || !file}>Import CSV</button>
    </form>
    {loadError && <p role="alert">{loadError}</p>}
    {imports.map(item => <p key={item.kind}>
      {item.kind === 'pages' ? 'Pages' : 'Queries'} · {item.row_count.toLocaleString()} rows · imported {new Date(item.imported_at).toLocaleString()}
    </p>)}
  </section>;
}

export function Performance({profile, request, act, busy}) {
  const [days, setDays] = useState(28);
  const [report, setReport] = useState(null);
  return <section className="card panel">
    <h1>Business performance</h1>
    <SearchConsoleImport profile={profile} request={request} act={act} busy={busy}/>
    <form className="actions" onSubmit={e => {
      e.preventDefault();
      act(async () => setReport(await request(`/analytics?profile=${profile}&days=${days}`)), 'Report loaded.');
    }}>
      <label>Reporting window<select value={days} onChange={e => setDays(Number(e.target.value))}>
        {[28, 90, 365].map(value => <option key={value} value={value}>{value} days</option>)}
      </select></label>
      <button className="primary" disabled={busy}>Load report</button>
    </form>
    {report && <>
      <p>{report.dates.startDate} to {report.dates.endDate}</p>
      {report.ga4 && <dl>
        <dt>GA4 sessions</dt><dd>{report.ga4.sessions.toLocaleString()}</dd>
        <dt>GA4 users</dt><dd>{report.ga4.users.toLocaleString()}</dd>
        <dt>Total revenue</dt><dd>{report.ga4.revenue} {report.ga4.currency}</dd>
      </dl>}
      {report.search_console && <>
        <dl><dt>Organic clicks</dt><dd>{report.search_console.clicks.toLocaleString()}</dd>
        <dt>Search impressions</dt><dd>{report.search_console.impressions.toLocaleString()}</dd></dl>
        <h2>Top organic queries</h2>
        {report.search_console.queries.map(row => <div className="activity" key={row.keys[0]}>{row.keys[0]}<span>{row.clicks} clicks</span></div>)}
      </>}
    </>}
  </section>;
}
