# PhotoStudio V9 (Web)

Web application migrated from the original PhotoStudio V9 Python/PySide6 desktop repository to React + TypeScript + Vite so it runs on Node.js port 3000.

## Running Locally

```bash
npm install
npm run dev
```

The dev server listens on `0.0.0.0:3000`.

## Ported Features

- **Golden Taupe Design System**: Both `golden_dark` and `golden_light` themes ported from the original Qt design tokens.
- **Library & Organization**: Home, Photos, Videos, Albums, Favourites, Folders, Trash, time-scope grouping (`All` / `Years` / `Months` / `Days`), search, and real browser file import.
- **Manual People & AI Face Review**: Manual-only People profiles (never auto-merged) and a Pending Face Review queue (70%–89% confirm / reject / skip).
- **Quick Editor**: HTML5 Canvas editor with brightness, contrast, saturation, golden warmth, rotate, flip, aspect crop, Smart Auto-Enhance, save copy to library, and PNG export.
- **Private Album Vault**: Real browser-side PBKDF2-SHA256 + AES-256-GCM encryption via Web Crypto API.
- **Task Manager, Fleet & Tools**: Card/Table/Morning Review Task Manager, Distributed Workers, Android Mobile Sync, Online Task Manager (`127.0.0.1:8770`), Duplicates, Media Health, Storage, and Sorting Drafts.

## Desktop-Only Native Features Omitted / Simulated

- Native PySide6 desktop windowing and filesystem directory watchers.
- Local ONNX Runtime (`YuNet` + `SFace`) face embedding inference and native FFmpeg remuxing.
- On-disk SQLite WAL database (replaced with browser `localStorage` persistence).
- Local Tailscale Serve HTTPS daemon and Windows NSIS worker installer packaging.
