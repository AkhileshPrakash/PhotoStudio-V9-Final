import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Lock, Unlock, Plus, Trash2, Eye, ShieldAlert, Download } from 'lucide-react';
import { PhotoStudioStore } from '../store/usePhotoStudioStore';
import {
  createVaultVerifier,
  decryptBytes,
  encryptBytes,
  verifyVaultPassword,
} from '../utils/vaultCrypto';
import { VaultEntry } from '../types';

export const PrivateVaultView: React.FC<{ store: PhotoStudioStore; onStatus: (msg: string) => void }> = ({
  store,
  onStatus,
}) => {
  const [passwordInput, setPasswordInput] = useState('');
  const [activePassword, setActivePassword] = useState<string | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [previewName, setPreviewName] = useState<string>('');
  const fileRef = useRef<HTMLInputElement>(null);
  const previewUrlRef = useRef<string | null>(null);

  const hasVault = store.state.vaultVerifier !== null;
  const driveMounted = store.state.settings.driveMounted;
  const autoLockMinutes = store.state.settings.vaultAutoLockMinutes;

  useEffect(() => {
    previewUrlRef.current = previewUrl;
  }, [previewUrl]);

  // Revoke any active decrypted Blob URL when leaving the Private Vault view
  useEffect(() => {
    return () => {
      if (previewUrlRef.current) {
        URL.revokeObjectURL(previewUrlRef.current);
        previewUrlRef.current = null;
      }
    };
  }, []);

  const lockVault = useCallback(
    (reason: string) => {
      if (previewUrlRef.current) {
        URL.revokeObjectURL(previewUrlRef.current);
        previewUrlRef.current = null;
      }
      setPreviewUrl(null);
      setPreviewName('');
      setActivePassword(null);
      onStatus(reason);
    },
    [onStatus]
  );

  // Enforce configured vaultAutoLockMinutes inactivity timer while unlocked
  useEffect(() => {
    if (!activePassword || autoLockMinutes <= 0) return;
    const timeoutMs = autoLockMinutes * 60 * 1000;
    let timer = window.setTimeout(() => {
      lockVault(`Private Vault auto-locked after ${autoLockMinutes} min of inactivity`);
    }, timeoutMs);

    const resetTimer = () => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => {
        lockVault(`Private Vault auto-locked after ${autoLockMinutes} min of inactivity`);
      }, timeoutMs);
    };

    const events: (keyof WindowEventMap)[] = ['pointerdown', 'keydown', 'mousemove'];
    events.forEach((ev) => window.addEventListener(ev, resetTimer, { passive: true }));
    return () => {
      window.clearTimeout(timer);
      events.forEach((ev) => window.removeEventListener(ev, resetTimer));
    };
  }, [activePassword, autoLockMinutes, lockVault]);

  const handleUnlockOrSetup = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    if (!driveMounted) return;
    if (passwordInput.length < 4) {
      setError('Password must be at least 4 characters.');
      return;
    }

    setBusy(true);
    try {
      if (!hasVault) {
        const verifier = await createVaultVerifier(passwordInput);
        store.setVaultVerifier(verifier);
        setActivePassword(passwordInput);
        setPasswordInput('');
        onStatus('Initialized AES-256-GCM Private Vault');
      } else if (store.state.vaultVerifier) {
        const ok = await verifyVaultPassword(passwordInput, store.state.vaultVerifier);
        if (!ok) {
          setError('Incorrect vault password.');
        } else {
          setActivePassword(passwordInput);
          setPasswordInput('');
          onStatus('Private Vault unlocked');
        }
      }
    } finally {
      setBusy(false);
    }
  };

  const handleLock = () => {
    lockVault('Private Vault locked');
  };

  const handleImportEncrypted = async (files: FileList) => {
    if (!activePassword) return;
    setBusy(true);
    try {
      for (let i = 0; i < files.length; i++) {
        const f = files[i];
        const buf = new Uint8Array(await f.arrayBuffer());
        const enc = await encryptBytes(buf, activePassword);
        const entry: VaultEntry = {
          id: `vlt-${Date.now()}-${i}`,
          name: f.name,
          mimeType: f.type || 'image/jpeg',
          size: f.size,
          addedAt: new Date().toISOString().slice(0, 19),
          ...enc,
        };
        store.addVaultEntry(entry);
      }
      onStatus(`Encrypted & stored ${files.length} file(s) with AES-256-GCM`);
    } finally {
      setBusy(false);
    }
  };

  const handlePreview = async (entry: VaultEntry) => {
    if (!activePassword) return;
    setBusy(true);
    try {
      const plain = await decryptBytes(entry, activePassword);
      if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current);
      const blob = new Blob([plain.buffer as ArrayBuffer], { type: entry.mimeType });
      setPreviewUrl(URL.createObjectURL(blob));
      setPreviewName(entry.name);
    } catch {
      onStatus('Failed to decrypt vault entry');
    } finally {
      setBusy(false);
    }
  };

  const handleRestore = async (entry: VaultEntry, removeAfterRestore = false) => {
    if (!activePassword) return;
    setBusy(true);
    try {
      const plain = await decryptBytes(entry, activePassword);
      const blob = new Blob([plain.buffer as ArrayBuffer], { type: entry.mimeType });
      const dlUrl = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = dlUrl;
      a.download = entry.name;
      a.click();
      window.setTimeout(() => URL.revokeObjectURL(dlUrl), 1000);
      if (removeAfterRestore) {
        store.removeVaultEntry(entry.id);
      }
      onStatus(`Restored decrypted file: ${entry.name}`);
    } catch {
      onStatus('Failed to decrypt & restore vault entry');
    } finally {
      setBusy(false);
    }
  };

  if (!driveMounted) {
    return (
      <div className="flex flex-col items-center justify-center h-full p-8 text-center space-y-3">
        <ShieldAlert size={44} style={{ color: 'var(--warning)' }} />
        <h2 className="text-[18px] font-bold m-0">Drive Disconnected</h2>
        <p className="text-[13px] max-w-sm m-0" style={{ color: 'var(--text-muted)' }}>
          Mount the storage volume in Settings to access the AES-256-GCM Private Vault.
        </p>
      </div>
    );
  }

  if (!activePassword) {
    return (
      <div className="flex items-center justify-center h-full p-6">
        <form onSubmit={handleUnlockOrSetup} className="ps-card p-7 w-full max-w-sm text-center space-y-4">
          <div
            className="w-14 h-14 rounded-full mx-auto flex items-center justify-center"
            style={{ backgroundColor: 'var(--bg-elevated)', border: '1px solid var(--accent)' }}
          >
            <Lock size={26} style={{ color: 'var(--accent-ink)' }} />
          </div>
          <div>
            <h2 className="text-[17px] font-bold m-0">
              {hasVault ? 'Encrypted Private Vault' : 'Create Private Vault'}
            </h2>
            <p className="text-[12px] mt-1 mb-0" style={{ color: 'var(--text-muted)' }}>
              {hasVault
                ? 'Enter password to unlock AES-256-GCM encrypted media.'
                : 'Set a vault password. Media is encrypted locally using PBKDF2-SHA256 + AES-256-GCM.'}
            </p>
          </div>
          <input
            type="password"
            className="ps-input w-full"
            placeholder="Vault Password"
            value={passwordInput}
            onChange={(e) => setPasswordInput(e.target.value)}
            autoFocus
          />
          {error && (
            <div className="text-[12px] font-medium" style={{ color: 'var(--error)' }}>
              {error}
            </div>
          )}
          <button type="submit" className="ps-btn-primary w-full" disabled={busy}>
            <Unlock size={14} /> {hasVault ? 'Unlock Vault' : 'Initialize & Unlock'}
          </button>
        </form>
      </div>
    );
  }

  return (
    <div className="flex flex-col h-full min-h-0 p-4 gap-3">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <input
            ref={fileRef}
            type="file"
            multiple
            accept="image/*"
            className="hidden"
            onChange={(e) => {
              if (e.target.files?.length) {
                handleImportEncrypted(e.target.files);
                e.target.value = '';
              }
            }}
          />
          <button className="ps-btn-primary" disabled={busy} onClick={() => fileRef.current?.click()}>
            <Plus size={14} /> Import & Encrypt Image
          </button>
          <span className="text-[12px]" style={{ color: 'var(--text-muted)' }}>
            {store.state.vaultEntries.length} encrypted file(s) · AES-256-GCM active
          </span>
        </div>
        <button className="ps-btn-danger" onClick={handleLock}>
          <Lock size={14} /> Lock Vault
        </button>
      </div>

      <div className="flex-1 grid grid-cols-1 lg:grid-cols-3 gap-4 min-h-0">
        <div className="ps-card p-3 overflow-y-auto space-y-2">
          {store.state.vaultEntries.length === 0 ? (
            <div className="text-center py-10 text-[12.5px]" style={{ color: 'var(--text-muted)' }}>
              No encrypted files yet. Click "Import & Encrypt Image" to store a photo inside the vault.
            </div>
          ) : (
            store.state.vaultEntries.map((entry) => (
              <div
                key={entry.id}
                className="flex items-center justify-between gap-2 p-2.5 rounded border"
                style={{ backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border)' }}
              >
                <div className="min-w-0">
                  <div className="text-[12.5px] font-semibold truncate">{entry.name}</div>
                  <div className="text-[11px]" style={{ color: 'var(--text-muted)' }}>
                    {(entry.size / 1024).toFixed(1)} KB · {entry.addedAt.slice(0, 10)}
                  </div>
                </div>
                <div className="flex gap-1 shrink-0">
                  <button className="ps-btn !p-1.5" onClick={() => handlePreview(entry)} title="Decrypt & Preview">
                    <Eye size={14} />
                  </button>
                  <button
                    className="ps-btn !p-1.5"
                    onClick={() => handleRestore(entry, true)}
                    title="Restore & Unhide"
                    aria-label={`Restore ${entry.name}`}
                  >
                    <Download size={14} />
                  </button>
                  <button
                    className="ps-btn-danger !p-1.5"
                    onClick={() => {
                      store.removeVaultEntry(entry.id);
                      if (previewName === entry.name) {
                        if (previewUrlRef.current) {
                          URL.revokeObjectURL(previewUrlRef.current);
                          previewUrlRef.current = null;
                        }
                        setPreviewUrl(null);
                        setPreviewName('');
                      }
                    }}
                    title="Delete"
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
              </div>
            ))
          )}
        </div>

        <div
          className="lg:col-span-2 ps-card flex flex-col items-center justify-center p-4 overflow-hidden"
          style={{ backgroundColor: '#0d0f0c' }}
        >
          {previewUrl ? (
            <div className="flex flex-col items-center gap-2 max-h-full">
              <img src={previewUrl} alt={previewName} className="max-h-[460px] object-contain rounded" />
              <span className="text-[12px]" style={{ color: 'var(--text-secondary)' }}>
                Decrypted in-memory: {previewName}
              </span>
            </div>
          ) : (
            <span className="text-[13px]" style={{ color: 'var(--text-muted)' }}>
              Select an encrypted item to decrypt and preview in memory
            </span>
          )}
        </div>
      </div>
    </div>
  );
};
