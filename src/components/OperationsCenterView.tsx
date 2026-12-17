import React from 'react';
import {
  Gauge,
  Server,
  Database,
  HardDrive,
  Smartphone,
  Cpu,
  ShieldCheck,
  Power,
  RefreshCw,
  ShieldOff,
} from 'lucide-react';
import { PhotoStudioStore } from '../store/usePhotoStudioStore';
import { PhotoStudioApiClient } from '../api/photostudioClient';

export const OperationsCenterView: React.FC<{
  store: PhotoStudioStore;
  onStatus: (msg: string) => void;
}> = ({ store, onStatus }) => {
  const { state, connection } = store;
  const isNativeConnected = state.settings.runtimeMode === 'native' && connection.status === 'connected';

  return (
    <div className="p-4 space-y-4 overflow-y-auto h-full">
      {/* Top KPI Bento Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3">
        <div className="ps-card p-4 space-y-1">
          <div className="flex items-center justify-between text-[11.5px]" style={{ color: 'var(--text-muted)' }}>
            <span>Ubuntu Controller</span>
            <Server size={15} style={{ color: 'var(--accent-ink)' }} />
          </div>
          <div className="text-[16px] font-bold">
            {state.settings.runtimeMode === 'preview'
              ? 'Preview Mode (Demo)'
              : connection.status === 'connected'
              ? `Online (v${connection.controllerVersion})`
              : 'Disconnected'}
          </div>
          <div className="text-[11px] font-mono truncate" style={{ color: 'var(--text-secondary)' }}>
            {state.settings.controllerUrl}
          </div>
        </div>

        <div className="ps-card p-4 space-y-1">
          <div className="flex items-center justify-between text-[11.5px]" style={{ color: 'var(--text-muted)' }}>
            <span>Database &amp; Storage</span>
            <Database size={15} style={{ color: 'var(--info)' }} />
          </div>
          <div className="text-[16px] font-bold">
            {state.settings.runtimeMode === 'native' ? 'SQLite WAL v15' : 'Browser Preview Store'}
          </div>
          <div className="text-[11px]" style={{ color: state.settings.driveMounted ? 'var(--success)' : 'var(--error)' }}>
            External Drive: {state.settings.driveMounted ? 'Mounted & Verified' : 'Disconnected (Safe Offline)'}
          </div>
        </div>

        <div className="ps-card p-4 space-y-1">
          <div className="flex items-center justify-between text-[11.5px]" style={{ color: 'var(--text-muted)' }}>
            <span>Android Companion</span>
            <Smartphone size={15} style={{ color: 'var(--success)' }} />
          </div>
          <div className="text-[16px] font-bold">
            {state.mobileDevices.filter((d) => d.status !== 'revoked').length} Paired Installs
          </div>
          <div className="text-[11px]" style={{ color: 'var(--text-secondary)' }}>
            Contract 1.1.1-ps7.0.0 · TLS Pinned
          </div>
        </div>

        <div className="ps-card p-4 space-y-1">
          <div className="flex items-center justify-between text-[11.5px]" style={{ color: 'var(--text-muted)' }}>
            <span>Distributed Workers</span>
            <Cpu size={15} style={{ color: 'var(--accent-ink)' }} />
          </div>
          <div className="text-[16px] font-bold">
            {state.workers.filter((w) => w.approved && w.status === 'online').length} Active Nodes
          </div>
          <div className="text-[11px]" style={{ color: 'var(--text-secondary)' }}>
            Ed25519 Signed · Atomic Leases
          </div>
        </div>
      </div>

      {/* Ubuntu + Windows Workers Telemetry */}
      <div className="ps-card p-4 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-[14.5px] font-bold m-0 flex items-center gap-2">
            <Gauge size={16} style={{ color: 'var(--accent-ink)' }} />
            Compute Nodes &amp; Resource Telemetry (PC Controller Parity)
          </h2>
          <span className="text-[11.5px]" style={{ color: 'var(--text-muted)' }}>
            Ubuntu Primary Authority · No Shared Network SQLite Writes
          </span>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-3">
          {state.workers.map((w) => (
            <div
              key={w.deviceId}
              className="p-3.5 rounded-2xl border space-y-2.5"
              style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="font-bold text-[13px]">{w.name}</div>
                  <div className="text-[11px]" style={{ color: 'var(--text-muted)' }}>{w.cpuModel}</div>
                </div>
                <span
                  className="px-2 py-0.5 rounded-full text-[10.5px] font-bold uppercase"
                  style={{
                    backgroundColor: w.status === 'online' ? 'var(--success)' : w.status === 'pending_approval' ? 'var(--warning)' : 'var(--bg-input)',
                    color: w.status === 'offline' ? 'var(--text-muted)' : '#0D1510',
                  }}
                >
                  {w.status.replace('_', ' ')}
                </span>
              </div>

              <div className="space-y-1.5 text-[11.5px]">
                <div className="flex justify-between">
                  <span style={{ color: 'var(--text-secondary)' }}>CPU</span>
                  <span className="font-mono">{w.cpuPercent}% ({w.threads} threads)</span>
                </div>
                <div className="h-1.5 rounded-full overflow-hidden" style={{ backgroundColor: 'var(--bg-input)' }}>
                  <div className="h-full" style={{ width: `${w.cpuPercent}%`, backgroundColor: 'var(--accent)' }} />
                </div>
                <div className="flex justify-between">
                  <span style={{ color: 'var(--text-secondary)' }}>RAM</span>
                  <span className="font-mono">{w.ramUsedGb.toFixed(1)} / {w.ramTotalGb.toFixed(1)} GB</span>
                </div>
                <div className="h-1.5 rounded-full overflow-hidden" style={{ backgroundColor: 'var(--bg-input)' }}>
                  <div
                    className="h-full"
                    style={{
                      width: `${w.ramTotalGb > 0 ? Math.min(100, (w.ramUsedGb / w.ramTotalGb) * 100) : 0}%`,
                      backgroundColor: 'var(--info)',
                    }}
                  />
                </div>
              </div>

              <div className="flex flex-wrap gap-1.5 pt-1">
                {w.macAddress && (
                  <button
                    className="ps-btn !py-1 !text-[11px]"
                    onClick={async () => {
                      if (isNativeConnected) {
                        try {
                          const client = new PhotoStudioApiClient({
                            baseUrl: state.settings.controllerUrl,
                            deviceId: store.credentials.deviceId,
                            authToken: store.credentials.authToken,
                          });
                          await client.sendWorkerWol(w.deviceId);
                        } catch (err) {
                          onStatus(err instanceof Error ? err.message : `Failed Wake-on-LAN for ${w.name}`);
                          return;
                        }
                      }
                      onStatus(`Queued Wake-on-LAN packet to ${w.name} (${w.macAddress})`);
                    }}
                  >
                    <Power size={12} /> Wake-on-LAN
                  </button>
                )}
                {!w.approved && (
                  <button
                    className="ps-btn-primary !py-1 !text-[11px]"
                    onClick={async () => {
                      const res = await store.approveWorker(w.deviceId, true);
                      onStatus(res.ok ? `Approved worker ${w.name}` : res.error || `Failed to approve ${w.name}`);
                    }}
                  >
                    <ShieldCheck size={12} /> Approve
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Android Installations + Security Controls */}
      <div className="ps-card p-4 space-y-3">
        <h3 className="text-[14px] font-bold m-0 flex items-center gap-2">
          <HardDrive size={15} style={{ color: 'var(--info)' }} />
          Android Companion Installations (Normal &amp; Secure Folder Isolation)
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {state.mobileDevices.map((dev) => (
            <div
              key={dev.deviceId}
              className="p-3.5 rounded-2xl border flex flex-col justify-between gap-2.5"
              style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}
            >
              <div className="flex items-start justify-between">
                <div>
                  <div className="font-bold text-[13px]">{dev.name}</div>
                  <div className="text-[11.5px]" style={{ color: 'var(--text-muted)' }}>
                    {dev.model} · {dev.installationType} · {dev.appVersion}
                  </div>
                </div>
                <span
                  className="px-2 py-0.5 rounded-full text-[10.5px] font-bold"
                  style={{
                    backgroundColor: dev.status === 'revoked' ? 'var(--error)' : 'var(--success)',
                    color: dev.status === 'revoked' ? '#FFFFFF' : '#0D1510',
                  }}
                >
                  {dev.status}
                </span>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2 text-[11.5px]">
                <span style={{ color: 'var(--text-secondary)' }}>
                  Synced: {dev.syncedCount} · Pending: {dev.pendingUpload} · Private Auth: {dev.privateAuthorized ? 'Granted' : 'Denied'}
                </span>
                <div className="flex gap-1.5">
                  <button
                    className="ps-btn !py-1 !text-[11px]"
                    disabled={dev.status === 'revoked'}
                    onClick={() => {
                      store.triggerMobileSync(dev.deviceId);
                      onStatus(`Triggered delta sync for ${dev.name}`);
                    }}
                  >
                    <RefreshCw size={12} /> Sync
                  </button>
                  <button
                    className="ps-btn-danger !py-1 !text-[11px]"
                    disabled={dev.status === 'revoked'}
                    onClick={async () => {
                      const res = await store.revokeMobileDevice(dev.deviceId);
                      onStatus(res.ok ? `Revoked device token for ${dev.name}` : res.error || `Failed to revoke ${dev.name}`);
                    }}
                  >
                    <ShieldOff size={12} /> Revoke
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
