// Procedural SVG data-URI artwork so the sample library works 100% offline and can be loaded onto <canvas> for the Quick Editor.

function svgToDataUrl(svg: string): string {
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg.trim())}`;
}

export function makePhotoArtwork(opts: {
  palette: [string, string, string];
  label: string;
  scene: 'mountain' | 'portrait' | 'coast' | 'city' | 'forest' | 'studio';
  seed?: number;
}): string {
  const [c1, c2, c3] = opts.palette;
  const s = opts.seed ?? 1;

  let shapes = '';
  if (opts.scene === 'mountain') {
    shapes = `
      <circle cx="${160 + (s * 37) % 480}" cy="130" r="46" fill="${c3}" opacity="0.88"/>
      <path d="M0 440 L180 210 L340 360 L530 180 L800 440 Z" fill="${c2}" opacity="0.85"/>
      <path d="M0 540 L260 280 L480 420 L670 250 L800 540 Z" fill="#171815" opacity="0.72"/>
      <rect x="0" y="450" width="800" height="150" fill="#171815" opacity="0.45"/>
    `;
  } else if (opts.scene === 'portrait') {
    shapes = `
      <radialGradient id="glow" cx="50%" cy="38%" r="55%">
        <stop offset="0%" stop-color="${c3}" stop-opacity="0.45"/>
        <stop offset="100%" stop-color="${c1}" stop-opacity="0"/>
      </radialGradient>
      <rect width="800" height="600" fill="url(#glow)"/>
      <circle cx="400" cy="230" r="88" fill="${c2}" opacity="0.92"/>
      <path d="M235 560 C240 410, 315 350, 400 350 C485 350, 560 410, 565 560 Z" fill="${c2}" opacity="0.85"/>
      <rect x="305" y="138" width="190" height="190" rx="8" fill="none" stroke="#D4AF37" stroke-width="2.5" stroke-dasharray="8 6" opacity="0.55"/>
    `;
  } else if (opts.scene === 'coast') {
    shapes = `
      <circle cx="580" cy="145" r="52" fill="${c3}" opacity="0.9"/>
      <rect x="0" y="310" width="800" height="290" fill="${c2}" opacity="0.85"/>
      <path d="M0 360 Q200 330 400 365 T800 350 L800 600 L0 600 Z" fill="#171815" opacity="0.42"/>
      <path d="M0 430 Q220 405 420 440 T800 425 L800 600 L0 600 Z" fill="${c3}" opacity="0.22"/>
    `;
  } else if (opts.scene === 'city') {
    shapes = `
      <rect x="60" y="210" width="90" height="390" fill="${c2}" opacity="0.85"/>
      <rect x="175" y="140" width="110" height="460" fill="#1d2229" opacity="0.92"/>
      <rect x="310" y="185" width="95" height="415" fill="${c2}" opacity="0.8"/>
      <rect x="430" y="110" width="130" height="490" fill="#15191f" opacity="0.95"/>
      <rect x="590" y="230" width="120" height="370" fill="${c2}" opacity="0.75"/>
      <g fill="${c3}" opacity="0.75">
        <rect x="200" y="170" width="18" height="12"/><rect x="235" y="170" width="18" height="12"/>
        <rect x="200" y="210" width="18" height="12"/><rect x="235" y="250" width="18" height="12"/>
        <rect x="460" y="150" width="22" height="14"/><rect x="505" y="150" width="22" height="14"/>
        <rect x="460" y="195" width="22" height="14"/><rect x="505" y="240" width="22" height="14"/>
      </g>
    `;
  } else if (opts.scene === 'forest') {
    shapes = `
      <ellipse cx="400" cy="540" rx="460" ry="110" fill="#151b14" opacity="0.8"/>
      <polygon points="160,150 70,480 250,480" fill="${c2}" opacity="0.9"/>
      <polygon points="340,110 230,490 450,490" fill="#1d2e20" opacity="0.92"/>
      <polygon points="530,145 430,490 630,490" fill="${c2}" opacity="0.85"/>
      <polygon points="680,190 590,495 770,495" fill="#19281c" opacity="0.9"/>
      <circle cx="620" cy="115" r="36" fill="${c3}" opacity="0.85"/>
    `;
  } else {
    shapes = `
      <circle cx="240" cy="280" r="140" fill="${c2}" opacity="0.65"/>
      <circle cx="520" cy="310" r="160" fill="${c3}" opacity="0.38"/>
      <rect x="220" y="180" width="360" height="240" rx="14" fill="none" stroke="${c3}" stroke-width="3" opacity="0.7"/>
    `;
  }

  return svgToDataUrl(`
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 600" width="800" height="600">
      <defs>
        <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stop-color="${c1}"/>
          <stop offset="100%" stop-color="${c2}"/>
        </linearGradient>
      </defs>
      <rect width="800" height="600" fill="url(#bg)"/>
      ${shapes}
      <rect x="24" y="544" width="240" height="32" rx="6" fill="#171815" opacity="0.58"/>
      <text x="38" y="565" fill="#FDFBD4" font-family="Inter, sans-serif" font-size="14" font-weight="600">${opts.label}</text>
    </svg>
  `);
}
