// Browser-native AES-256-GCM encryption via Web Crypto API (mirrors photostudio/services/vault.py)

const PBKDF2_ITERATIONS = 120_000;

function bytesToBase64(bytes: Uint8Array): string {
  let binary = '';
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunk));
  }
  return btoa(binary);
}

function base64ToBytes(b64: string): Uint8Array {
  const binary = atob(b64);
  const out = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) {
    out[i] = binary.charCodeAt(i);
  }
  return out;
}

async function deriveKey(password: string, salt: Uint8Array): Promise<CryptoKey> {
  const enc = new TextEncoder();
  const keyMaterial = await crypto.subtle.importKey(
    'raw',
    enc.encode(password),
    'PBKDF2',
    false,
    ['deriveKey']
  );
  return crypto.subtle.deriveKey(
    {
      name: 'PBKDF2',
      salt: salt.buffer as ArrayBuffer,
      iterations: PBKDF2_ITERATIONS,
      hash: 'SHA-256',
    },
    keyMaterial,
    { name: 'AES-GCM', length: 256 },
    false,
    ['encrypt', 'decrypt']
  );
}

export async function createVaultVerifier(password: string): Promise<{
  saltB64: string;
  ivB64: string;
  cipherB64: string;
}> {
  const payload = new TextEncoder().encode('PHOTOSTUDIO_V9_VAULT_OK');
  return encryptBytes(payload, password);
}

export async function verifyVaultPassword(
  password: string,
  verifier: { saltB64: string; ivB64: string; cipherB64: string }
): Promise<boolean> {
  try {
    const plain = await decryptBytes(verifier, password);
    const text = new TextDecoder().decode(plain);
    return text === 'PHOTOSTUDIO_V9_VAULT_OK';
  } catch {
    return false;
  }
}

export async function encryptBytes(
  data: Uint8Array,
  password: string
): Promise<{ saltB64: string; ivB64: string; cipherB64: string }> {
  const salt = crypto.getRandomValues(new Uint8Array(16));
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const key = await deriveKey(password, salt);
  const encrypted = await crypto.subtle.encrypt(
    { name: 'AES-GCM', iv: iv.buffer as ArrayBuffer },
    key,
    data.buffer as ArrayBuffer
  );
  return {
    saltB64: bytesToBase64(salt),
    ivB64: bytesToBase64(iv),
    cipherB64: bytesToBase64(new Uint8Array(encrypted)),
  };
}

export async function decryptBytes(
  record: { saltB64: string; ivB64: string; cipherB64: string },
  password: string
): Promise<Uint8Array> {
  const salt = base64ToBytes(record.saltB64);
  const iv = base64ToBytes(record.ivB64);
  const cipher = base64ToBytes(record.cipherB64);
  const key = await deriveKey(password, salt);
  const decrypted = await crypto.subtle.decrypt(
    { name: 'AES-GCM', iv: iv.buffer as ArrayBuffer },
    key,
    cipher.buffer as ArrayBuffer
  );
  return new Uint8Array(decrypted);
}
