'use client';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

const API = ''; // Same-origin requests are reverse-proxied to FastAPI by Next.js.
type Job = {
  id: string; prompt: string; model: string; aspect_ratio: string; duration: number;
  resolution: string; status: string; progress: number; created_at: number; error?: string;
};

export default function Home() {
  const [token, setToken] = useState('');
  const [password, setPassword] = useState('');
  const [signedIn, setSignedIn] = useState(false);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [videoUrls, setVideoUrls] = useState<Record<string, string>>({});
  const videoUrlsRef = useRef<Record<string, string>>({});
  const [prompt, setPrompt] = useState('');
  const [model, setModel] = useState('CogVideoX-2B');
  const [ratio, setRatio] = useState('16:9');
  const [duration, setDuration] = useState(5);
  const [resolution, setResolution] = useState('480p');
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [apiOnline, setApiOnline] = useState(false);
  const [tab, setTab] = useState('create');

  const headers = useMemo(() => ({ Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' }), [token]);

  const loadJobs = useCallback(async (authToken = token) => {
    if (!authToken) return;
    try {
      const response = await fetch(`${API}/api/jobs`, { headers: { Authorization: `Bearer ${authToken}` } });
      if (response.status === 401) { setSignedIn(false); setToken(''); return; }
      if (response.ok) setJobs(await response.json());
    } catch { setNotice('Cannot reach the API. Check that the backend is running.'); }
  }, [token]);

  useEffect(() => {
    let active = true;
    const checkApi = async () => {
      try {
        const response = await fetch('/api/health', { cache: 'no-store' });
        if (active) setApiOnline(response.ok);
      } catch {
        if (active) setApiOnline(false);
      }
    };
    checkApi();
    const timer = window.setInterval(checkApi, 30000);
    return () => { active = false; window.clearInterval(timer); };
  }, []);

  useEffect(() => {
    const saved = window.localStorage.getItem('studio_token');
    if (saved) { setToken(saved); setSignedIn(true); loadJobs(saved); }
  }, [loadJobs]);

  useEffect(() => {
    if (!signedIn) return;
    const timer = window.setInterval(() => loadJobs(), 5000);
    return () => window.clearInterval(timer);
  }, [signedIn, loadJobs]);

  // Video elements cannot attach the studio's bearer token themselves.
  // Fetch completed files with auth, then give the player a temporary blob URL.
  useEffect(() => {
    let active = true;
    const completedJobs = jobs.filter(job => job.status === 'completed' && !videoUrlsRef.current[job.id]);
    completedJobs.forEach(async job => {
      try {
        const response = await fetch(`/api/videos/${job.id}`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (!response.ok) return;
        const url = URL.createObjectURL(await response.blob());
        if (!active) { URL.revokeObjectURL(url); return; }
        videoUrlsRef.current[job.id] = url;
        setVideoUrls({ ...videoUrlsRef.current });
      } catch {
        // The next job refresh can retry a failed preview request.
      }
    });
    return () => { active = false; };
  }, [jobs, token]);

  useEffect(() => () => {
    Object.values(videoUrlsRef.current).forEach(url => URL.revokeObjectURL(url));
    videoUrlsRef.current = {};
  }, []);

  async function login(e: React.FormEvent) {
    e.preventDefault(); setBusy(true); setNotice('');
    try {
      const r = await fetch(`${API}/api/auth/login`, { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify({password}) });
      const data = await r.json();
      if (!r.ok) throw new Error(data.detail || 'Login failed');
      setToken(data.token); window.localStorage.setItem('studio_token', data.token);
      setSignedIn(true); setPassword(''); await loadJobs(data.token);
    } catch (err) { setNotice(err instanceof Error ? err.message : 'Login failed'); }
    finally { setBusy(false); }
  }

  async function createJob(e: React.FormEvent) {
    e.preventDefault();
    if (prompt.trim().length < 3) { setNotice('Please enter a more detailed prompt.'); return; }
    setBusy(true); setNotice('');
    try {
      const r = await fetch(`${API}/api/jobs`, { method:'POST', headers, body:JSON.stringify({prompt,model,aspect_ratio:ratio,duration,resolution}) });
      const data = await r.json();
      if (!r.ok) throw new Error(data.detail || 'Could not create job');
      setPrompt(''); setNotice('Your video job has been added to the queue.'); setTab('library'); await loadJobs();
    } catch (err) { setNotice(err instanceof Error ? err.message : 'Could not create job'); }
    finally { setBusy(false); }
  }

  async function retryJob(job: Job) {
    setBusy(true); setNotice('');
    try {
      const response = await fetch('/api/jobs', {
        method: 'POST',
        headers,
        body: JSON.stringify({
          prompt: job.prompt, model: job.model, aspect_ratio: job.aspect_ratio,
          duration: job.duration, resolution: job.resolution,
        }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || 'Could not retry job');
      setNotice('A new job was created from the original settings.');
      setTab('library');
      await loadJobs();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'Could not retry job');
    } finally {
      setBusy(false);
    }
  }

  async function cancelJob(jobId: string) {
    setNotice('');
    try {
      const response = await fetch(`/api/jobs/${jobId}/cancel`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || 'Could not cancel job');
      setNotice('Queued job cancelled.');
      await loadJobs();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'Could not cancel job');
    }
  }

  function signOut() {
    window.localStorage.removeItem('studio_token');
    Object.values(videoUrlsRef.current).forEach(url => URL.revokeObjectURL(url));
    videoUrlsRef.current = {}; setVideoUrls({});
    setToken(''); setSignedIn(false); setJobs([]); setTab('create');
  }

  if (!signedIn) return <main className="login-shell"><div className="login-card">
    <div className="brand-mark">V</div><p className="eyebrow">YOUR PRIVATE CREATIVE SPACE</p>
    <h1>AI Video Studio</h1><p className="muted">A quiet place to turn ideas into moving images.</p>
    <form onSubmit={login} className="login-form"><label>Studio password</label><input type="password" value={password} onChange={e=>setPassword(e.target.value)} placeholder="Enter your password" autoFocus required/><button disabled={busy}>{busy?'Signing in…':'Enter studio'} <span>↗</span></button></form>
    {notice && <p className="notice">{notice}</p>}<p className="tiny">Private access · Personal edition</p>
  </div></main>;

  const completed = jobs.filter(j=>j.status==='completed').length;
  const active = jobs.filter(j=>j.status==='processing'||j.status==='queued').length;

  return <main className="app-shell">
    <aside className="sidebar">
      <div className="brand"><div className="brand-mark small">V</div><div><strong>VISION</strong><span>AI VIDEO STUDIO</span></div></div>
      <div className="side-label">WORKSPACE</div>
      <button className={`nav-item ${tab==='create'?'active':''}`} onClick={()=>setTab('create')}><span>✳</span> Create video</button>
      <button className={`nav-item ${tab==='library'?'active':''}`} onClick={()=>setTab('library')}><span>▦</span> My library <b>{jobs.length}</b></button>
      <div className="side-bottom"><div className={apiOnline ? "worker-status online" : "worker-status offline"}><i/> API {apiOnline ? "online" : "offline"}</div><button className="logout" onClick={signOut}>↪ Sign out</button></div>
    </aside>
    <section className="main-area">
      <header className="topbar"><div><span className="crumb">WORKSPACE</span><span className="slash">/</span><strong>{tab==='create'?'CREATE VIDEO':'MY LIBRARY'}</strong></div><div className="top-right"><span className="private-pill"><i/> PRIVATE STUDIO</span><div className="avatar">K</div></div></header>
      <div className="content">
        {tab==='create' ? <>
          <div className="page-heading"><div><p className="eyebrow">THE CREATIVE WORKSPACE</p><h1>Bring your ideas <em>to life.</em></h1><p className="muted">Describe the scene. Choose your settings. Let the model do the rest.</p></div><div className="heading-orb">✳</div></div>
          <div className="stats-row"><div className="stat"><span>GENERATED VIDEOS</span><strong>{completed.toString().padStart(2,'0')}</strong></div><div className="stat"><span>IN THE QUEUE</span><strong>{active.toString().padStart(2,'0')}</strong></div><div className="stat"><span>SELECTED MODEL</span><strong className="model-stat">{model}</strong></div></div>
          <form className="create-card" onSubmit={createJob}>
            <div className="card-head"><div><span className="step">01</span><h2>Describe your video</h2></div><span className="hint">TEXT TO VIDEO</span></div>
            <textarea value={prompt} onChange={e=>setPrompt(e.target.value)} maxLength={2000} placeholder="A cinematic aerial shot gliding over a misty African coastline at golden hour, waves rolling gently onto a quiet beach, warm sunlight breaking through soft clouds…"/>
            <div className="prompt-foot"><span>Be descriptive. Include camera movement, lighting, mood and subject.</span><span>{prompt.length}/2000</span></div>
            <div className="divider"/>
            <div className="card-head settings-head"><div><span className="step">02</span><h2>Generation settings</h2></div><span className="hint">CONFIGURE OUTPUT</span></div>
            <div className="settings-grid">
              <label>MODEL<select value={model} onChange={e=>setModel(e.target.value)}><option>CogVideoX-2B</option><option disabled>CogVideoX-5B — coming later</option><option disabled>Future model — coming later</option></select></label>
              <label>ASPECT RATIO<select value={ratio} onChange={e=>setRatio(e.target.value)}><option>16:9</option><option>9:16</option><option>1:1</option></select></label>
              <label>DURATION<select value={duration} onChange={e=>setDuration(Number(e.target.value))}><option value={5}>5 seconds</option><option value={6}>6 seconds</option><option value={8}>8 seconds</option><option value={10}>10 seconds</option></select></label>
              <label>RESOLUTION<select value={resolution} onChange={e=>setResolution(e.target.value)}><option>480p</option><option>720p</option></select></label>
            </div>
            <p className="model-note">CogVideoX-2B is currently connected. 8s/10s outputs hold the final frame after the model clip; 720p is upscaled.</p><p className="model-note">CogVideoX-2B is currently connected. 8s/10s outputs hold the final frame after the model clip; 720p is upscaled.</p><div className="submit-row"><p><span className="spark">✦</span> Generation runs on your connected GPU worker.</p><button className="generate-btn" disabled={busy}>{busy?'Submitting…':'Generate video'} <span>↗</span></button></div>
          </form>
          {notice && <p className="notice inline-notice">{notice}</p>}
          <div className="bottom-note"><span>✧</span> Your studio. Your ideas. Your creative freedom.</div>
        </> : <>
          <div className="library-heading"><div><p className="eyebrow">YOUR CREATIONS</p><h1>My <em>library.</em></h1><p className="muted">Every idea, prompt and finished frame in one place.</p></div><button className="outline-btn" onClick={()=>setTab('create')}>＋ New video</button></div>
          {jobs.length===0 ? <div className="empty-state"><div className="empty-icon">▧</div><h2>Your story starts here.</h2><p className="muted">Videos you create will appear in this library.</p><button className="generate-btn" onClick={()=>setTab('create')}>Create your first video ↗</button></div> :
            <div className="job-grid">{jobs.map(job=><article className="job-card" key={job.id}><div className="video-preview">
              {job.status==='completed' && videoUrls[job.id] ? <video controls preload="metadata" src={videoUrls[job.id]} /> : <div className="preview-placeholder"><span>{job.status==='failed'?'!':job.status==='cancelled'?'×':'✳'}</span><small>{job.status==='queued'?'WAITING IN QUEUE':job.status==='processing'?'GENERATING…':job.status==='cancelled'?'CANCELLED':'GENERATION FAILED'}</small>{job.status==='processing'&&<div className="progress"><i style={{width:`${job.progress}%`}}/></div>}</div>}
            </div><div className="job-info"><div className="job-title">{job.prompt}</div><div className="job-meta"><span>{job.model}</span><span>{job.duration}s · {job.aspect_ratio}</span><span className={`status ${job.status}`}>{job.status}</span></div>{job.error&&<p className="error-text">{job.error}</p>}{job.status==='queued'&&<button className="cancel-job" onClick={()=>cancelJob(job.id)}>Cancel queued job</button>}{job.status==='failed'&&<button className="retry-job" onClick={()=>retryJob(job)}>↻ Retry with same settings</button>}{job.status==='completed'&&<a className="download" href={`${API}/api/videos/${job.id}`} download={`${job.id}.mp4`} onClick={e=>{e.preventDefault();fetch(`${API}/api/videos/${job.id}`,{headers:{Authorization:`Bearer ${token}`}}).then(r=>r.blob()).then(b=>{const u=URL.createObjectURL(b);const a=document.createElement('a');a.href=u;a.download=`${job.id}.mp4`;a.click();URL.revokeObjectURL(u);});}}>↓ Download MP4</a>}</div></article>)}</div>}
        </>}
      </div>
    </section>
  </main>;
}
