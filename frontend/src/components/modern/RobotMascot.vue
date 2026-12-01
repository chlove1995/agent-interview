<template>
  <svg class="robot-mascot" viewBox="0 0 210 205" fill="none" aria-hidden="true">
    <defs>
      <linearGradient id="robot-shell" x1="55" y1="20" x2="160" y2="155" gradientUnits="userSpaceOnUse"><stop stop-color="white"/><stop offset=".48" stop-color="#eef2ff"/><stop offset="1" stop-color="#9695ff"/></linearGradient>
      <linearGradient id="robot-screen" x1="72" y1="50" x2="149" y2="112"><stop stop-color="#2a2f71"/><stop offset="1" stop-color="#101633"/></linearGradient>
      <linearGradient id="robot-tablet" x1="30" y1="130" x2="120" y2="193"><stop stop-color="#86dfff"/><stop offset="1" stop-color="#7477fa"/></linearGradient>
      <radialGradient id="robot-glow"><stop stop-color="#e0e8ff" stop-opacity=".8"/><stop offset="1" stop-color="#e0e8ff" stop-opacity="0"/></radialGradient>
      <filter id="robot-shadow"><feDropShadow dx="0" dy="8" stdDeviation="7" flood-color="#26269f" flood-opacity=".22"/></filter>
    </defs>
    <ellipse cx="116" cy="111" rx="94" ry="90" fill="url(#robot-glow)"/>
    <g filter="url(#robot-shadow)" transform="rotate(-7 110 100)">
      <path d="M90 127c-17 9-25 35-20 52h82c5-20-2-44-20-52" fill="url(#robot-shell)"/>
      <rect x="60" y="26" width="111" height="112" rx="48" fill="url(#robot-shell)" stroke="white" stroke-opacity=".7" stroke-width="2"/>
      <rect x="68" y="52" width="91" height="65" rx="24" fill="url(#robot-screen)" stroke="#8281f4" stroke-width="3"/>
      <ellipse cx="88" cy="78" rx="6" ry="10" fill="#69e4ff"/><ellipse cx="137" cy="78" rx="6" ry="10" fill="#69e4ff"/>
      <path d="M107 96q8 7 15-1" stroke="#70eaff" stroke-width="3" stroke-linecap="round"/>
      <ellipse cx="170" cy="80" rx="14" ry="24" fill="#8986f6" stroke="#dddfff" stroke-width="3"/>
      <ellipse cx="173" cy="79" rx="8" ry="17" fill="#343990" stroke="#68dcff" stroke-width="2"/>
      <path d="m35 128 71-2a8 8 0 0 1 8 5l24 55-78 3Z" fill="url(#robot-tablet)" stroke="#d9f5ff" stroke-width="2"/>
      <text x="64" y="167" fill="white" font-family="Arial,sans-serif" font-size="29" font-weight="800">AI</text>
      <ellipse cx="61" cy="164" rx="12" ry="18" transform="rotate(-25 61 164)" fill="url(#robot-shell)"/>
      <path d="M151 145c16 4 13 22-1 25l-24-9c-12-4-8-19 4-17Z" fill="url(#robot-shell)" stroke="#d8deff"/>
    </g>
    <path d="m35 48 3 7 7 3-7 3-3 7-3-7-7-3 7-3Z" fill="white" fill-opacity=".8"/>
    <circle cx="181" cy="24" r="4" fill="#b4f0ff"/>
  </svg>
</template>
