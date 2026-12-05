/** Iconos en línea (trazo 1.6, 16px) para no depender de librerías. */
const base = {
  width: 16,
  height: 16,
  viewBox: '0 0 24 24',
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth: 1.7,
  strokeLinecap: 'round',
  strokeLinejoin: 'round',
};

export const IconPanel = (p) => (
  <svg {...base} {...p}><rect x="3" y="3" width="7" height="9" /><rect x="14" y="3" width="7" height="5" /><rect x="14" y="12" width="7" height="9" /><rect x="3" y="16" width="7" height="5" /></svg>
);
export const IconCaja = (p) => (
  <svg {...base} {...p}><path d="M21 8.5 12 3 3 8.5v7L12 21l9-5.5z" /><path d="M3 8.5 12 14l9-5.5" /><path d="M12 14v7" /></svg>
);
export const IconPersonas = (p) => (
  <svg {...base} {...p}><circle cx="9" cy="8" r="3.2" /><path d="M2.8 20c.6-3.4 3.1-5.2 6.2-5.2s5.6 1.8 6.2 5.2" /><path d="M17 11.4a3 3 0 1 0 0-6" /><path d="M18 20c-.2-2.4-1.2-4-2.8-4.8" /></svg>
);
export const IconPin = (p) => (
  <svg {...base} {...p}><path d="M12 21s6.5-6.1 6.5-11a6.5 6.5 0 1 0-13 0C5.5 14.9 12 21 12 21z" /><circle cx="12" cy="10" r="2.4" /></svg>
);
export const IconAvion = (p) => (
  <svg {...base} {...p}><path d="M3 13.5 21 4l-4 9.5 4 7-3.5-.6L12 16l-4.5 3.9L4 20l1.5-4z" /></svg>
);
export const IconBillete = (p) => (
  <svg {...base} {...p}><rect x="2.5" y="7" width="19" height="10" rx="2" /><circle cx="12" cy="12" r="2.6" /><path d="M6 12h.01M18 12h.01" /></svg>
);
export const IconCombo = (p) => (
  <svg {...base} {...p}><path d="M4 8h16l-1.2 11.2a2 2 0 0 1-2 1.8H7.2a2 2 0 0 1-2-1.8L4 8z" /><path d="M9 8V6a3 3 0 0 1 6 0v2" /></svg>
);
export const IconGrafico = (p) => (
  <svg {...base} {...p}><path d="M3 20h18" /><path d="M6 20V11" /><path d="M11 20V6" /><path d="M16 20v-6" /><path d="M21 20V9" /></svg>
);
export const IconAjustes = (p) => (
  <svg {...base} {...p}><circle cx="12" cy="12" r="3" /><path d="M12 2v3M12 19v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M2 12h3M19 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1" /></svg>
);
export const IconBuscar = (p) => (
  <svg {...base} {...p}><circle cx="11" cy="11" r="7" /><path d="m20 20-3.6-3.6" /></svg>
);
export const IconSync = (p) => (
  <svg {...base} {...p}><path d="M20 11a8 8 0 0 0-13.7-5.3L3 9" /><path d="M3 4v5h5" /><path d="M4 13a8 8 0 0 0 13.7 5.3L21 15" /><path d="M21 20v-5h-5" /></svg>
);
export const IconCampana = (p) => (
  <svg {...base} {...p}><path d="M18 15.5V11a6 6 0 1 0-12 0v4.5L4 18h16z" /><path d="M10 21h4" /></svg>
);
export const IconSalir = (p) => (
  <svg {...base} {...p}><path d="M15 4h4v16h-4" /><path d="M11 8l-4 4 4 4" /><path d="M7 12h9" /></svg>
);
export const IconAlerta = (p) => (
  <svg {...base} {...p}><path d="M12 3 2.5 20h19z" /><path d="M12 9v5" /><path d="M12 17h.01" /></svg>
);
export const IconCerrar = (p) => (
  <svg {...base} {...p}><path d="m6 6 12 12M18 6 6 18" /></svg>
);
export const IconMas = (p) => (
  <svg {...base} {...p}><path d="M12 5v14M5 12h14" /></svg>
);
