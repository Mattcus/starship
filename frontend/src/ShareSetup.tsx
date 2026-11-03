import React, { useState } from 'react';
import { Copy, KeyRound, Share } from 'lucide-react';
import { api, del, post } from './lib/api';
import { Card, Notice, useLoad } from './components/ui';

/** Set up the iPhone Share Sheet shortcut. iPhones don't let home screen web apps appear in the Share Sheet themselves. */
export default function ShareSetup() {
  const status = useLoad(() => api<{ enabled: boolean }>('/capture/status'));
  const [token, setToken] = useState('');
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const address = `${location.origin}/api/capture`;
  async function create() {
    setError('');
    try { setToken((await post<{ token: string }>('/capture/token')).token); await status.reload(); } catch (e) { setError((e as Error).message); }
  }
  async function revoke() {
    setError('');
    try { await del('/capture/token'); setToken(''); setNotice('Sharing is off. The old key no longer works.'); await status.reload(); } catch (e) { setError((e as Error).message); }
  }
  async function copy(value: string) {
    try { await navigator.clipboard.writeText(value); setNotice('Copied.'); } catch { setNotice('Press and hold the text to copy it.'); }
  }
  const enabled = status.data?.enabled;
  return <Card kicker="From any app" title="Share to Starship" action={<Share size={17} />}>
    {error && <Notice error>{error}</Notice>}{notice && <Notice>{notice}</Notice>}
    <p className="muted">Share a link or call-out from any app. The crew reads it, files it under New in your pipeline, and sends you a notification. It's the same as Extract, without opening Starship.</p>
    <div className="row" style={{ marginTop: 12 }}>
      <button className="btn btn-primary" onClick={create}><KeyRound size={15} /> {enabled ? 'Replace share key' : 'Create share key'}</button>
      {enabled && <button className="btn" onClick={revoke}>Turn off</button>}</div>
    {token && <div className="share-key"><span className="kicker">Your key, shown only once</span><code>{token}</code><button className="btn btn-sm" onClick={() => copy(token)}><Copy size={14} /> Copy key</button></div>}
    {(enabled || token) && <ol className="share-steps">
      <li>Open <b>Shortcuts</b> on your iPhone, tap <b>+</b> and name it <b>Send to Starship</b>.</li>
      <li>Tap the info button and turn on <b>Show in Share Sheet</b>. Allow URLs and text.</li>
      <li>Add <b>Get Contents of URL</b> with this address: <code>{address}</code> <button className="btn btn-quiet btn-sm" onClick={() => copy(address)}><Copy size={13} /> Copy</button></li>
      <li>Set Method to <b>POST</b>. Add a header named <code>Authorization</code> with the value <code>Bearer</code>, a space, then your key.</li>
      <li>Set Request Body to <b>JSON</b>. Add a text field named <code>text</code> and choose <b>Shortcut Input</b> as its value.</li>
    </ol>}
    <p className="meta" style={{ marginTop: 10 }}>The key can only send items to your pipeline. Treat it like a password, and replace it if it ever leaks. Your phone needs to be able to reach Starship, as it does for the app.</p>
  </Card>;
}
