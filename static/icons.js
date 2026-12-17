// Shared, locally drawn outline icons.
const paths = {
  grid: '<rect x="3" y="3" width="7" height="7" rx="1.4"/><rect x="14" y="3" width="7" height="7" rx="1.4"/><rect x="3" y="14" width="7" height="7" rx="1.4"/><rect x="14" y="14" width="7" height="7" rx="1.4"/>',
  users: '<circle cx="9" cy="8" r="3.5"/><path d="M2 20v-1a6 5 0 0 1 6-5h2a6 5 0 0 1 6 5v1m0-16a3.5 3.5 0 0 1 0 7m2 3a5 5 0 0 1 4 5v1"/>',
  clipboard: '<rect x="5" y="4" width="14" height="17" rx="2"/><rect x="9" y="2" width="6" height="4" rx="1" fill="white"/><path d="M9 11h6m-6 5h4"/>',
  chart: '<path d="M4 4v16h17M9 15v-4m5 4V5m5 10V8"/>',
  plus: '<path d="M5 12h14M12 5v14"/>',
  close: '<path d="m6 6 12 12M6 18 18 6"/>',
  drop: '<path d="M12 2C10 5 5 10 5 14a7 7 0 0 0 14 0c0-4-5-9-7-12Z"/>',
  pin: '<path d="M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="2.8"/>',
  down: '<path d="m6 9 6 6 6-6"/>',
  arrow: '<path d="M4 12h16m-6-6 6 6-6 6"/>',
  search: '<circle cx="10.5" cy="10.5" r="7.5"/><path d="m16 16 5 5"/>',
  sort: '<path d="M8 20V4M4 8l4-4 4 4m4-4v16m-4-4 4 4 4-4"/>',
  map: '<path d="m2 6 7-3 6 3 7-3v15l-7 3-6-3-7 3Zm7-3v15m6-12v15"/>',
  shield: '<path d="M12 2 4 5v6q0 7 8 11 8-4 8-11V5Zm-4 9 3 3 5-5"/>',
  external: '<path d="M20 12v7a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1h7m3 0h5v5m0-5L10 14"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-9v.2"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 6.8V12l3.5 2"/>',
  pulse: '<path d="M3 12H1m3-3a5.4 5.4 0 0 1 8-4 5.4 5.4 0 0 1 8 4M4 15l8 7 8-7m-17-3h5l2-4 3 8 2-4h8"/>',
  heart: '<path d="M12 21 4 13C-2 6 7 0 12 6c5-6 14 0 8 7Z"/>',
  check: '<path d="m4 12 5 5L20 6"/>',
  pause: '<path d="M8 5v14M16 5v14" stroke-width="3"/>',
  alert: '<path d="M4 17v-4a8 8 0 0 1 16 0v4M3 17h18v4H3Zm9-16v1M2 5l2 2m18-2-2 2M8 13a4 4 0 0 1 4-4"/>',
  send: '<path d="M21 3 3 10l8 3 3 8Zm0 0L11 13"/>',
  locate: '<path d="M21 3 3 11l8 2 2 8Z"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 6 0 1 1 16 0"/>'
};

function icon(name) {
  return '<svg class="icon i-' + name + '" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.85">' + paths[name] + '</svg>';
}

document.querySelectorAll('[data-i]').forEach(el => el.outerHTML = icon(el.dataset.i));
