'use client';

import {Editorial, Performance, Research} from './growth';
import {useCallback, useEffect, useState} from 'react';

const empty = {
  slug: '', locale: '', title: '', description: '', cta: '', script: '',
  format: 'portrait', recipe: 'tour', voice_preset: '',
};

async function request(path, data) {
  const response = await fetch('/api' + path, data === undefined ? {} : {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data),
  });
  if (!response.ok) {
    const details = await response.json().catch(() => ({}));
    const error = new Error(typeof details.detail === 'string' ? details.detail :
      details.detail?.map(issue => issue.msg).join('. ') || `Request failed (${response.status})`);
    error.status = response.status;
    throw error;
  }
  return response.json();
}

function VoicePicker({voices, locale, recipe, ...props}) {
  const supported = (voices || []).filter(voice => voice.languages.includes(locale?.split('-')[0]));
  const clonedDefault = recipe === 'animation' && locale?.split('-')[0] === 'en';
  return <label>Narration voice<select name="voice_preset" {...props}>
    <option value="">{clonedDefault ? 'Cloned English (story default)' : 'Profile default'}</option>
    {supported.map(voice => <option key={voice.id} value={voice.id}>{voice.label}</option>)}
  </select></label>;
}

function Mark() {
  return <span className="mark" aria-hidden="true">P<span>✦</span></span>;
}

export default function Studio() {
  const [data, setData] = useState(undefined);
  const [form, setForm] = useState(empty);
  const [brief, setBrief] = useState('');
  const [tab, setTab] = useState('Create');
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [password, setPassword] = useState('');
  const [destination, setDestination] = useState('');
  const [review, setReview] = useState(null);
  const [profileKey, setProfileKey] = useState('');

  const refresh = useCallback(async () => {
    try {
      setData(await request(profileKey ? `/studio?profile=${encodeURIComponent(profileKey)}` : '/studio'));
    } catch (error) {
      if (error.status === 401) setData(null);
      else setMessage(error.message);
    }
  }, [profileKey]);
  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 5000);
    return () => clearInterval(timer);
  }, [refresh]);

  async function act(callback, success) {
    setBusy(true);
    setMessage('');
    try {
      await callback();
      setMessage(success);
      await refresh();
    } catch (error) {
      setMessage(error.message);
    } finally {
      setBusy(false);
    }
  }

  const tools = data?.catalog?.data.tools || [];
  const languages = data?.catalog?.data.languages || [];
  const jobs = data?.jobs || [];
  const profile = data?.profiles?.[data.profile];
  const story = form.recipe === 'animation';
  const graphic = story || form.recipe === 'graphic' || profile?.discovery === 'manual';
  const tool = tools.find(option => option.slug === form.slug);
  const variants = graphic ? [...new Set(story ? ['en', ...languages] : languages)].map(locale => [locale, '']) : Object.entries(tool?.variants || {}).sort();
  const running = jobs.filter(job => ['queued', 'running'].includes(job.state)).length;
  const done = jobs.filter(job => job.state === 'succeeded' && job.kind === 'render').length;
  const readyForReview = jobs.filter(job => job.state === 'succeeded' && job.kind === 'render' && !job.approved_at && !job.dismissed_at);
  const selectedJob = jobs.find(job => job.id === review);
  const languageNames = new Intl.DisplayNames(['en'], {type: 'language'});
  const set = (key, value) => setForm(previous => ({...previous, [key]: value}));

  if (!data) return <div className="signin">
    <form className="card login" onSubmit={event => {
      event.preventDefault();
      act(async () => {await request('/login', {password}); setPassword('');}, '');
    }}>
      <Mark/><h1>Marketing Studio</h1>
      {data === undefined ? <p>{message || 'Connecting to the studio…'}</p> : <>
        <p>Sign in to manage PDFTool4U campaigns.</p>
        <label>Admin password<input type="password" value={password} required autoComplete="current-password" onChange={e => setPassword(e.target.value)}/></label>
        <button className="primary" disabled={busy}>Sign in</button>
        {message && <p role="status">{message}</p>}
      </>}
    </form>
  </div>;

  return <div className="shell">
    <aside className="rail">
      <div className="brand"><Mark/><div><strong>{profile.name}</strong><small>Marketing Studio</small></div></div>
      <nav aria-label="Workspace">
        {Object.entries({Create: '✦', Catalog: '◈', Jobs: '≋', Review: '✓', Editorial: '✎', Research: '⌕', Performance: '▤'}).map(([name, glyph]) =>
          <button key={name} aria-current={tab === name ? 'page' : undefined} onClick={() => setTab(name)}>
            <span aria-hidden="true">{glyph}</span>{name}{name === 'Review' && readyForReview.length > 0 && <b>{readyForReview.length}</b>}
          </button>)}
      </nav>
      <button className="signout" onClick={() => act(() => request('/logout', {}), '')}>Sign out</button>
    </aside>
    <main>
      <header className="top"><label className="profile">Business or channel<select value={data.profile} onChange={event => {
        setProfileKey(event.target.value); setForm(empty); setBrief(''); setReview(null); setDestination(''); setMessage('');
      }}>{Object.entries(data.profiles).map(([key, item]) => <option value={key} key={key}>{item.name}</option>)}</select></label>
        {profile.discovery !== 'manual' && <button onClick={() => act(() => request(`/discovery?profile=${data.profile}`, {}), 'Catalog refresh queued. Follow it in Jobs.')} disabled={busy}>↻ Refresh catalog</button>}
      </header>
      <div className="body">
        {message && <div className="notice" role="status">{message}<button aria-label="Dismiss message" onClick={() => setMessage('')}>×</button></div>}
        {tab === 'Create' && <>
          <section className="hero">
            <div className="hero-copy"><h1>Create a campaign</h1><p>{profile.discovery === 'manual' ? 'Produce a branded, narrated video for your channel.' : 'Turn a live website demo into a narrated video for your audience.'}</p></div>
            <div className="hero-art" aria-hidden="true"><div className="orbit"/><div className="frame"><i>▶</i><span/><span/></div><div className="spark">✦</div></div>
          </section>
          {profile.discovery !== 'manual' && <section className="card automation">
            <div>
              <h2>Automatic campaigns</h2>
              <p>Queue one website video per day for review using built-in English, Spanish or Hindi scripts.</p>
              {data.automation?.enabled && <small role="status">{data.automation.status}</small>}
            </div>
            <button className={data.automation?.enabled ? '' : 'primary'} disabled={busy}
              onClick={() => act(
                () => request('/automation', {profile: data.profile, enabled: !data.automation?.enabled}),
                data.automation?.enabled ? 'Automatic campaigns paused.' : 'Automatic campaigns enabled. Follow the first job in Jobs.',
              )}>{data.automation?.enabled ? 'Pause automation' : 'Enable automation'}</button>
          </section>}
          <div className="stats">
            {[[tools.length, 'Discovered tools', '◈'], [languages.length, 'Site languages', '◎'], [running, 'Active jobs', '≋'], [done, 'Rendered videos', '▷']].map(([value, label, glyph]) =>
              <div className="card stat" key={label}><span className="stat-icon" aria-hidden="true">{glyph}</span><div><strong>{value}</strong><small>{label}</small></div></div>)}
          </div>
          <div className="create-grid">
            <form className="card editor" onSubmit={e => {
              e.preventDefault();
              act(async () => {const job = await request('/content', {...form, profile: data.profile, slug: graphic ? 'channel-video' : form.slug, recipe: story ? 'animation' : graphic ? 'graphic' : form.recipe}); setReview(job.id); setTab('Jobs');}, 'Campaign saved and render queued.');
            }}>
              <h2>Campaign details</h2>
              {!tools.length && !graphic && <p>Refresh the catalog to load the live pages and their available languages.</p>}
              <label>Campaign type<select value={story ? 'animation' : graphic ? 'graphic' : 'recording'} onChange={e => {
                const recipe = e.target.value === 'recording' ? 'tour' : e.target.value;
                setForm({...form, locale: recipe === 'animation' ? 'en' : '', slug: '', recipe, voice_preset: ''});
              }}>{profile.discovery !== 'manual' && <option value="recording">Website recording</option>}
                <option value="graphic">Branded graphics</option><option value="animation">Story animation</option>
              </select></label>
              <div className="two">
                {!graphic && <label>Website page<select value={form.slug} required onChange={e => {
                  const slug = e.target.value;
                  setForm({...form, slug, locale: '', voice_preset: '', recipe: slug === 'jpg-to-pdf' ? 'jpg' : 'tour'});
                }}><option value="">Choose a tool</option>{tools.map(tool => <option key={tool.slug} value={tool.slug}>{tool.name}</option>)}</select></label>}
                <label>Language<select aria-label="Language" value={form.locale} required disabled={!graphic && !tool} onChange={e => setForm({...form, locale: e.target.value, voice_preset: ''})}>
                  <option value="">Choose a language</option>{variants.map(([lang]) => <option key={lang} value={lang}>{languageNames.of(lang)}</option>)}
                </select></label>
                <VoicePicker voices={data.voices} locale={form.locale} recipe={form.recipe}
                  value={form.voice_preset} onChange={event => set('voice_preset', event.target.value)} />
              </div>
              <label>Title<input required maxLength={90} value={form.title} onChange={e => set('title', e.target.value)} placeholder="Turn a JPG into a PDF"/></label>
              <label>Call to action<input required maxLength={70} value={form.cta} onChange={e => set('cta', e.target.value)} placeholder="Try JPG to PDF"/></label>
              <label>Description<textarea maxLength={3000} value={form.description} onChange={e => set('description', e.target.value)} rows={2}/></label>
              <label>Generation brief<input value={brief} maxLength={3000} onChange={e => setBrief(e.target.value)} placeholder="Optional. Describe the audience and message."/></label>
              <button type="button" disabled={busy || !form.locale || brief.length < 5} onClick={() => act(async () => {
                const result = await request('/generate', {profile: data.profile, kind: story ? 'story' : 'video', locale: form.locale, brief, source: form.script});
                setForm(item => ({...item, title: result.title, description: result.description, cta: result.cta, script: result.body}));
              }, 'Narration drafted. Review it before rendering.')}>Generate script</button>
              {story && data.profile === 'pdftool4u' && form.locale === 'en' && <button type="button" onClick={() => setForm(item => ({
                ...item, title: 'Turn a photo into a PDF', cta: 'Try JPG to PDF',
                script: 'A form needs a PDF, but all you have is a photo.\nOpen PDF Tool for You and choose your JPG image.\nMake your PDF, download it, and send it when you’re ready.',
              }))}>Use JPG to PDF story script</button>}
              <label>Narration script<textarea required maxLength={1400} value={form.script} onChange={e => set('script', e.target.value)} rows={5} placeholder="Enter one caption per line."/></label>
              <label className="import">Import a .txt script<input type="file" accept=".txt,text/plain" onChange={async e => {
                const file = e.target.files?.[0];
                if (!file) return;
                if (file.size > 7000) {setMessage('The script file is too large.'); return;}
                try {
                  const value = await file.text();
                  if (value.length > 1400) setMessage('Keep scripts within 1,400 characters.');
                  else {set('script', value); setMessage('Script imported.');}
                } catch {setMessage('Could not read this script file.');}
              }}/></label>
              <div className="two">
                <label>Video format<select value={form.format} onChange={e => set('format', e.target.value)}><option value="portrait">Vertical · 1080 × 1920</option><option value="landscape">Landscape · 1920 × 1080</option></select></label>
                {!graphic && <label>Recording<select value={form.recipe} onChange={e => set('recipe', e.target.value)}>
                  {form.slug === 'jpg-to-pdf' && <option value="jpg">JPG conversion demo</option>}
                  <option value="tour">Page tour</option>
                </select></label>}
              </div>
              <button className="primary" disabled={busy || (!graphic && !tools.length) || (graphic && !story && !languages.length)}>Queue render <span aria-hidden="true">→</span></button>
            </form>
            <aside className="card overview">
              <div className="section-title"><h2>Recent activity</h2><button className="link-button" onClick={() => setTab('Jobs')}>View jobs →</button></div>
              {jobs.length === 0 ? <p>Catalog scans and video renders will appear here.</p> :
                jobs.slice(0, 6).map(job => <div key={job.id} className="activity">
                  <div><strong>{job.title || 'Website discovery'}</strong><small>{job.stage || 'Waiting for a worker'}</small></div>
                  <span className={'status ' + job.state}>{job.state}</span>
                </div>)}
            </aside>
          </div>
        </>}
        {tab === 'Editorial' && <Editorial key={data.profile} profile={data.profile} languages={languages} request={request} act={act} busy={busy}/>}
        {tab === 'Research' && <Research key={data.profile} profile={data.profile} tools={tools} request={request} act={act} busy={busy}/>}
        {tab === 'Performance' && <Performance key={data.profile} profile={data.profile} request={request} act={act} busy={busy}/>}
        {tab === 'Catalog'  && <section className="card panel">
          <h1>Website catalog</h1><p>{tools.length} tools · {languages.length} site languages</p>
          <p>{languages.map(lang => languageNames.of(lang)).join(' · ')}</p>
          {data.catalog?.updated_at && <p className="muted">Updated {new Date(data.catalog.updated_at).toLocaleString()}</p>}
          {tools.map(tool => <div className="activity" key={tool.slug}><strong>{tool.name}</strong><span>{Object.keys(tool.variants).length} variants</span></div>)}
        </section>}
        {(tab === 'Jobs' || tab === 'Review') && <section className="card panel">
          <h1>{tab === 'Jobs' ? 'Job monitor' : 'Content review'}</h1>
          {(tab === 'Jobs' ? jobs : jobs.filter(job => job.state === 'succeeded' && job.kind === 'render')).map(job =>
            <div key={job.id} className="activity">
              <div><strong>{job.title || 'Website discovery'}</strong><small>{job.locale && `${languageNames.of(job.locale)} · `}{job.stage || 'Waiting for a worker'} · {job.attempts} attempts{job.automated ? ' · Automatic' : ''}{job.approved_at ? ' · Approved' : ''}{job.dismissed_at ? ' · Dismissed' : ''}</small>
              {job.error && <p className="error">{job.error}</p>}</div>
              <div className="actions"><span className={'status ' + job.state}>{job.state}</span>
                {job.state === 'failed' && <button disabled={busy} onClick={() => act(() => request(`/jobs/${job.id}/retry`, {}), 'Retry queued.')}>Retry</button>}
                {job.kind === 'render' && job.state === 'succeeded' && <button onClick={() => setReview(job.id)}>Review video</button>}
              </div>
            </div>)}
          {(tab === 'Jobs' ? !jobs.length : !done) && <p>{tab === 'Jobs' ? 'No jobs yet.' : 'Completed videos will appear here.'}</p>}
          {selectedJob?.state === 'succeeded' && selectedJob.kind === 'render' && <article className="review">
            <div className="section-title"><h2>{selectedJob.title}</h2><button onClick={() => setReview(null)}>Close</button></div>
            <video key={review} controls playsInline preload="metadata" src={`/api/jobs/${review}/files/video`}>
              <track kind="captions" src={`/api/jobs/${review}/files/captions`} srcLang={selectedJob.locale} label={languageNames.of(selectedJob.locale)}/>
            </video>
            <p>{selectedJob.description}</p>{profile.youtube && <p>Channel <span>{profile.youtube}</span></p>}<pre>{selectedJob.script}</pre>
            <div className="actions">
              {(['graphic', 'animation'].includes(selectedJob.recipe) ? ['video', 'captions', 'pin'] : ['video', 'captions', 'recording', 'pin']).map(kind => <a className="button" key={kind} download href={`/api/jobs/${review}/files/${kind}`}>Download {kind}</a>)}

              {selectedJob.dismissed_at ? <span className="status">Dismissed</span> : selectedJob.approved_at ? <span className="status succeeded">Approved</span> :
                <button className="primary" disabled={busy} onClick={() => act(() => request(`/jobs/${review}/approve`, {}), 'Video approved. Connected accounts with auto-publish on are queued below.')}>Approve video</button>}
              {selectedJob.automated && !selectedJob.approved_at && !selectedJob.dismissed_at && <button disabled={busy}
                onClick={() => act(() => request(`/jobs/${review}/dismiss`, {}), 'Campaign dismissed.')}>Dismiss video</button>}
            </div>
            <form className="publish actions" key={review} onSubmit={event => {
              event.preventDefault();
              const voice_preset = new FormData(event.currentTarget).get('voice_preset');
              act(async () => {
                const result = await request(`/jobs/${review}/rerender`, {voice_preset});
                setReview(result.id);
                setTab('Jobs');
              }, 'A new render is queued using the selected voice and latest video settings.');
            }}>
              <VoicePicker voices={data.voices} locale={selectedJob.locale} recipe={selectedJob.recipe}
                defaultValue={selectedJob.voice_preset || ''} />
              <button disabled={busy}>Re-render</button>
            </form>
            {selectedJob.approved_at && data.publish_platforms.length > 0 && <form className="publish actions" onSubmit={e => {
              e.preventDefault();
              act(() => request(`/jobs/${review}/publish`, {platform: destination}), 'Publication queued. Follow its status below.');
            }}>
              <label>Approved destination<select value={destination} required onChange={e => setDestination(e.target.value)}>
                <option value="">Choose a destination</option>
                {data.publish_platforms.map(platform => <option key={platform} value={platform}>{platform === 'youtube' ? 'YouTube · private upload' : platform}</option>)}
              </select></label>
              <button className="primary" disabled={busy}>Queue publication</button>
            </form>}
            {data.publications.filter(item => item.job_id === review).map(item => <div className="activity" key={item.id}>
              <div><strong>{item.platform}</strong>{item.error && <small>{item.error}</small>}</div>
              <span>{item.state.replace('_', ' ')}{item.remote_id && ` · ${item.remote_id}`}</span>
            </div>)}
          </article>}
        </section>}
      </div>
    </main>
  </div>;
}
