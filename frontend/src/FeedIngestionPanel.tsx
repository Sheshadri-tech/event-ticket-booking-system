import { useEffect, useState } from 'react';

const API = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000';
type FeedLog = { id: string; partner_id: string; external_event_id: string; status: string; received_at: string };

export default function FeedIngestionPanel({ onToast }: { onToast: (message: string) => void }) {
  const [logs, setLogs] = useState<FeedLog[]>([]);
  const [running, setRunning] = useState(false);
  const headers = () => ({ Authorization: `Bearer ${localStorage.getItem('token')}`, 'Content-Type': 'application/json' });
  const load = async () => { const response = await fetch(`${API}/api/feeds/logs`, { headers: headers() }); if (response.ok) setLogs(await response.json()); };
  useEffect(() => { load().catch(() => undefined); }, []);
  const sync = async () => { setRunning(true); try { const response = await fetch(`${API}/api/feeds/sync-now`, { method: 'POST', headers: headers() }); if (!response.ok) throw new Error((await response.json()).detail || 'Feed sync failed'); const result = await response.json(); onToast(`Feed sync complete · ${result.synced_count} synced`); await load(); } catch (error) { onToast((error as Error).message); } finally { setRunning(false); } };
  return <div className="publish-card feed-panel"><div className="panel-heading"><div><h2>Live Feed Ingestion</h2><p>Partner catalog updates and automated sync activity.</p></div><button className="primary-btn" onClick={sync} disabled={running}>{running ? 'Syncing…' : 'Run Feed Sync Now'}</button></div>{logs.length ? logs.map(log => <div className="admin-row" key={log.id}><span>{log.partner_id} · {log.external_event_id}</span><small>{log.status} · {new Date(log.received_at).toLocaleString()}</small></div>) : <p className="muted">No feed activity recorded yet.</p>}</div>;
}
