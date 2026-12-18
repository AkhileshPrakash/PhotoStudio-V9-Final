import React, { useEffect, useState } from 'react';
import { WifiOff, RefreshCw, FlaskConical, Server, ShieldCheck } from 'lucide-react';
import { BackendConnectionState } from '../types';

interface NativeDisconnectedViewProps {
  controllerUrl: string;
  connection: BackendConnectionState;
  onUpdateUrl: (url: string) => void;
  onRetry: (url: string) => void;
  onSwitchToPreview: () => void;
}

export const NativeDisconnectedView: React.FC<NativeDisconnectedViewProps> = ({
  controllerUrl,
  connection,
  onUpdateUrl,
  onRetry,
  onSwitchToPreview,
}) => {
  const [urlInput, setUrlInput] = useState(controllerUrl);

  useEffect(() => {
    setUrlInput(controllerUrl);
  }, [controllerUrl]);

  return (
    <div className="h-full w-full flex items-center justify-center p-6 overflow-y-auto">
      <div className="ps-card p-7 max-w-xl w-full space-y-5">
        <div className="flex items-start gap-4">
          <div
            className="ps-icon-circle !w-12 !h-12"
            style={{ backgroundColor: 'rgba(248, 113, 113, 0.16)', color: 'var(--error)' }}
          >
            <WifiOff size={24} />
          </div>
          <div className="space-y-1">
            <div className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--error)' }}>
              Native Production Mode · Backend Disconnected
            </div>
            <h2 className="text-[19px] font-bold m-0">
              PhotoStudio Python Controller Unavailable
            </h2>
            <p className="text-[12.5px] m-0" style={{ color: 'var(--text-secondary)' }}>
              Native mode never silently falls back to synthetic preview data. Start the local Ubuntu/LAN Python controller (`controller_server.py` on HTTPS port 8767) and retry.
            </p>
          </div>
        </div>

        <div
          className="p-3.5 rounded-xl border text-[12px] font-mono space-y-1"
          style={{ backgroundColor: 'var(--bg-input)', borderColor: 'var(--border)' }}
        >
          <div>Endpoint: {controllerUrl}/api/mobile/v1/health</div>
          <div>Status: {connection.status}</div>
          {connection.lastCheckedAt && <div>Last check: {connection.lastCheckedAt}</div>}
          {connection.errorMessage && (
            <div style={{ color: 'var(--error)' }}>Detail: {connection.errorMessage}</div>
          )}
        </div>

        <form
          className="space-y-2.5"
          onSubmit={(e) => {
            e.preventDefault();
            onUpdateUrl(urlInput);
            onRetry(urlInput);
          }}
        >
          <label className="text-[12px] font-semibold flex items-center gap-1.5" style={{ color: 'var(--text-secondary)' }}>
            <Server size={13} /> Controller URL (localhost, LAN, or private Tailscale)
          </label>
          <div className="flex gap-2">
            <input
              className="ps-input flex-1 font-mono text-[12.5px]"
              value={urlInput}
              onChange={(e) => setUrlInput(e.target.value)}
              placeholder="https://127.0.0.1:8767"
            />
            <button type="submit" className="ps-btn-primary">
              <RefreshCw size={14} /> Reconnect
            </button>
          </div>
        </form>

        <div
          className="pt-4 border-t flex flex-wrap items-center justify-between gap-3"
          style={{ borderColor: 'var(--border)' }}
        >
          <span className="text-[11.5px] flex items-center gap-1.5" style={{ color: 'var(--text-muted)' }}>
            <ShieldCheck size={14} style={{ color: 'var(--success)' }} />
            Zero personal data uploaded · Local-first policy enforced
          </span>
          <button className="ps-btn" onClick={onSwitchToPreview}>
            <FlaskConical size={14} /> Switch to Browser Preview Mode
          </button>
        </div>
      </div>
    </div>
  );
};
