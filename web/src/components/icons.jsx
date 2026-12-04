// Small line icons (inline SVG, inherit the text colour).
const base = { fill: "none", stroke: "currentColor", strokeWidth: 1.7, strokeLinecap: "round", strokeLinejoin: "round", viewBox: "0 0 24 24", "aria-hidden": true };
const small = (size) => ({ ...base, style: { width: size, height: size, flex: "none" } });

export const IconOverview = () => (<svg {...base}><rect x="3" y="3" width="7" height="9" rx="1.5" /><rect x="14" y="3" width="7" height="5" rx="1.5" /><rect x="14" y="12" width="7" height="9" rx="1.5" /><rect x="3" y="16" width="7" height="5" rx="1.5" /></svg>);
export const IconSearch = () => (<svg {...base}><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></svg>);
export const IconFacts = () => (<svg {...base}><path d="M9 11l3 3 8-8" /><path d="M20 12v7a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h9" /></svg>);
export const IconSources = () => (<svg {...base}><circle cx="12" cy="12" r="9" /><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18" /></svg>);
export const IconFilters = () => (<svg {...base}><path d="M4 6h16M7 12h10M10 18h4" /></svg>);
export const IconReport = () => (<svg {...base}><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" /><path d="M14 3v5h5M9 13h6M9 17h6" /></svg>);
export const IconCompanies = () => (<svg {...base}><path d="M3 21h18M5 21V7l7-4 7 4v14" /><path d="M9 21v-5h6v5M9 10h.01M15 10h.01M9 13h.01M15 13h.01" /></svg>);
export const IconSun = () => (<svg {...small(16)}><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></svg>);
export const IconMoon = () => (<svg {...small(16)}><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" /></svg>);
export const IconArrow = () => (<svg {...small(16)}><path d="M5 12h14M13 6l6 6-6 6" /></svg>);
export const IconExternal = () => (<svg {...small(13)} style={{ width: 13, height: 13, verticalAlign: "-1px" }}><path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5" /></svg>);
export const IconMenu = () => (<svg {...small(20)}><path d="M4 7h16M4 12h16M4 17h16" /></svg>);
export const IconClose = () => (<svg {...small(18)}><path d="M6 6l12 12M18 6 6 18" /></svg>);
export const IconDownload = () => (<svg {...small(15)}><path d="M12 4v11M7 10l5 5 5-5M5 20h14" /></svg>);
export const IconPanel = () => (<svg {...small(15)}><rect x="3" y="4" width="18" height="16" rx="2" /><path d="M15 4v16" /></svg>);
