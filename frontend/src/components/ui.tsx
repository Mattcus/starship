import React, { useCallback, useEffect, useRef, useState } from 'react';
import { X } from 'lucide-react';
import { colorFor, Crew } from '../lib/api';

export function PageHead({ kicker, title, intro, children }: { kicker?: string; title: string; intro?: React.ReactNode; children?: React.ReactNode }) {
  return <header className="page-head">
    <div>{kicker && <span className="kicker">{kicker}</span>}<h1>{title}</h1>{intro && <p>{intro}</p>}</div>
    {children && <div className="row">{children}</div>}
  </header>;
}

export function Card({ kicker, title, action, children, className = '' }: { kicker?: string; title?: React.ReactNode; action?: React.ReactNode; children: React.ReactNode; className?: string }) {
  return <section className={'card ' + className}>
    {(title || kicker || action) && <div className="card-head"><div>{kicker && <span className="kicker">{kicker}</span>}{title && <h2>{title}</h2>}</div>{action}</div>}
    {children}
  </section>;
}

export function Empty({ title, children }: { title: string; children?: React.ReactNode }) {
  return <div className="empty"><b>{title}</b>{children && <span>{children}</span>}</div>;
}

export function Avatar({ name, crew, small }: { name: string; crew?: Crew[]; small?: boolean }) {
  return <span className={'avatar' + (small ? ' sm' : '')} style={{ '--tint': colorFor(name, crew) } as React.CSSProperties} aria-hidden="true">{name.slice(0, 1).toUpperCase()}</span>;
}

export function Progress({ value, tone = '' }: { value: number; tone?: '' | 'gold' | 'flame' }) {
  const clamped = Math.max(0, Math.min(100, value));
  return <div className={'progress ' + tone} role="progressbar" aria-valuenow={clamped} aria-valuemin={0} aria-valuemax={100}><i style={{ width: `${clamped}%` }} /></div>;
}

export function Tabs<T extends string>({ value, options, onChange }: { value: T; options: { value: T; label: React.ReactNode }[]; onChange: (value: T) => void }) {
  return <div className="tabs" role="tablist">
    {options.map(option => <button key={option.value} role="tab" aria-selected={value === option.value}
      className={'tab' + (value === option.value ? ' is-active' : '')} onClick={() => onChange(option.value)}>{option.label}</button>)}
  </div>;
}

export function Modal({ title, kicker, onClose, children }: { title: string; kicker?: string; onClose: () => void; children: React.ReactNode }) {
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => { if (event.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);
  return <div className="scrim" onMouseDown={event => { if (event.target === event.currentTarget) onClose(); }}>
    <div className="modal" role="dialog" aria-modal="true" aria-label={title}>
      <div className="modal-head"><div>{kicker && <span className="kicker">{kicker}</span>}<h2>{title}</h2></div>
        <button type="button" className="icon-button" aria-label="Close" onClick={onClose}><X size={18} /></button></div>
      {children}
    </div>
  </div>;
}

export function Notice({ error, children }: { error?: boolean; children: React.ReactNode }) {
  return <div className={'notice' + (error ? ' error' : '')} role={error ? 'alert' : 'status'}>{children}</div>;
}

export function Skeleton({ lines = 3 }: { lines?: number }) {
  return <div className="stack" style={{ gap: 10 }}>{Array.from({ length: lines }, (_, index) =>
    <div key={index} className="skeleton" style={{ width: `${92 - index * 14}%` }} />)}</div>;
}

/** Load data once (and on demand), keeping the last good value while refreshing. */
export function useLoad<T>(loader: () => Promise<T>, deps: React.DependencyList = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const live = useRef(true);
  const reload = useCallback(async () => {
    setLoading(true);
    try { const value = await loader(); if (live.current) { setData(value); setError(''); } }
    catch (e) { if (live.current) setError((e as Error).message); }
    finally { if (live.current) setLoading(false); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(() => { live.current = true; void reload(); return () => { live.current = false; }; }, [reload]);
  return { data, setData, error, setError, loading, reload };
}
