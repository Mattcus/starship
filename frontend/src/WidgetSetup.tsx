import React, { useState } from 'react';
import { Copy, KeyRound, LayoutGrid } from 'lucide-react';
import { api, del, post, timeAgo } from './lib/api';
import { Card, Notice, useLoad } from './components/ui';

type Status = { enabled: boolean; last_used_at: string | null };

/** A home screen widget through the free Scriptable app. Web apps can't make iPhone widgets themselves. */
export default function WidgetSetup() {
  const status = useLoad(() => api<Status>('/widget/status'));
  const [script, setScript] = useState('');
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  async function create() {
    setError(''); setNotice('');
    try { setScript((await post<{ script: string }>('/widget/key')).script); await status.reload(); } catch (e) { setError((e as Error).message); }
  }
  async function revoke() {
    setError('');
    try { await del('/widget/key'); setScript(''); setNotice('The widget is off. It will show "Can\'t reach Starship" until you make a new key.'); await status.reload(); }
    catch (e) { setError((e as Error).message); }
  }
  async function copy() {
    try { await navigator.clipboard.writeText(script); setNotice('Script copied. Paste it into a new Scriptable script.'); } catch { setNotice('Press and hold in the box, choose Select All, then Copy.'); }
  }
  const enabled = status.data?.enabled;
  return <Card kicker="Home screen" title="iPhone widget" action={<LayoutGrid size={17} />}>
    {error && <Notice error>{error}</Notice>}{notice && <Notice>{notice}</Notice>}
    <p className="muted">Shows your objective and its quest, what's coming up, your 12-month tally, and when the crew or an approval is waiting on you, on your home or lock screen. Tapping it opens Starship. It uses the free Scriptable app, because iPhone widgets can't come from a web app. Do this on your phone, so you can paste the script straight in.</p>
    {enabled && !script && <p className="meta" style={{ marginTop: 8 }}>A widget key is active{status.data?.last_used_at ? `, last used ${timeAgo(status.data.last_used_at)}` : ', not used yet'}.</p>}
    <div className="row" style={{ marginTop: 12 }}>
      <button className="btn btn-primary" onClick={create}><KeyRound size={15} /> {enabled ? 'Make a new widget script' : 'Make widget script'}</button>
      {enabled && <button className="btn" onClick={revoke}>Turn off</button>}</div>
    {script && <div className="share-key"><span className="kicker">Your widget script, with its key inside. Shown only once. Only the newest script works, so paste this one in.</span>
      <textarea readOnly rows={5} value={script} onFocus={event => event.currentTarget.select()} style={{ width: '100%', fontFamily: 'var(--mono, monospace)', fontSize: 12 }} />
      <button className="btn btn-sm" onClick={copy}><Copy size={14} /> Copy script</button></div>}
    <ol className="share-steps">
      <li>Install <b>Scriptable</b> from the App Store. It's free.</li>
      <li>Tap <b>Make widget script</b> above, then <b>Copy script</b>.</li>
      <li>In Scriptable, tap <b>+</b>, paste, and name the script <b>Starship</b>. Tap ▶︎ once to check it shows your next action.</li>
      <li>Long-press your home screen, tap <b>Edit</b> then <b>Add Widget</b>, choose <b>Scriptable</b> and a size. Medium shows the most at a glance; large adds the next step and more coming up.</li>
      <li>Long-press the new widget, tap <b>Edit Widget</b>, and set Script to <b>Starship</b>. Set When Interacting to <b>Open URL</b> if you'd rather it skip Scriptable.</li>
    </ol>
    <p className="meta" style={{ marginTop: 10 }}>Set it up before the redesign? Make a new widget script and paste it over the old one to get the new look. The key can only read this summary. Making a new script stops every older one working, and the widget will say "new key" until you paste the newest in. iPhone refreshes widgets on its own schedule, usually every 15 minutes or so, and shows the last summary with "offline" when it can't reach your Mac.</p>
  </Card>;
}
