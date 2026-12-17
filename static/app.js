'use strict';

const $ = selector => document.querySelector(selector);
const $$ = selector => [...document.querySelectorAll(selector)];
const modal = $('#modal');
const pageNames = ['dashboard', 'donors', 'requests', 'analytics'];
const openStatuses = ['Pending', 'Accepted'];
let filters = {group: 'all', area: 'Dadar', scope: 'area'};
let data, requestFilter = 'All', layout = 'cards', mapFocus = '', sequence = 0;
let refreshTimer, toastTimer, busy = false;
let profileId = null;

// All template markup is local. Escape every alias before inserting it.
function escapeText(text) {
  const el = document.createElement('span');
  el.textContent = text;
  return el.innerHTML;
}
const alias = d => escapeText(d.alias);
const donor = id => data.directory.find(d => d.id === id);
const openRequest = id => data.requests.find(r => r.donor_id === id && openStatuses.includes(r.status));
const available = () => data.directory.filter(d => d.status === 'Available');
const page = () => pageNames.includes(location.hash.slice(1)) ? location.hash.slice(1) : 'dashboard';
const km = d => d.distance < 0.05 ? 'Area centre' : `${d.distance.toFixed(1)} km`;

// The server clock controls expiry. Tick locally without polling every second.
let syncedAt = 0;
function secondsLeft(expires) {
  const elapsed = Math.floor((performance.now() - syncedAt) / 1000);
  return Math.max(0, expires - data.now - elapsed);
}
function clockText(seconds) {
  const parts = [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60];
  return parts.map(n => String(n).padStart(2, '0')).join(':') + ' left';
}
function countdown(d) {
  const remaining = secondsLeft(d.expires);
  return `<div class="availability" data-expires="${d.expires}">
    <div class="last">${icon('clock')}Checked in ${ago(d.checked)}
      <span class="time-left" role="timer">${clockText(remaining)}</span></div>
    <progress aria-label="Check-in time remaining in seconds" max="${d.expires - d.checked}" value="${remaining}"></progress>
  </div>`;
}
function tick() {
  if (document.hidden || !data) return;
  $$('.availability[data-expires]').forEach(el => {
    const remaining = secondsLeft(Number(el.dataset.expires));
    el.querySelector('.time-left').textContent = clockText(remaining);
    el.querySelector('progress').value = remaining;
  });
}
setInterval(tick, 1000);

function ago(time) {
  const minutes = Math.max(0, Math.floor((data.now - time) / 60));
  if (minutes < 1) return 'just now';
  if (minutes < 60) return `${minutes} min ago`;
  if (minutes < 1440) return `${Math.floor(minutes / 60)} hr ${minutes % 60} min ago`;
  return `${Math.floor(minutes / 1440)} days ago`;
}
function options(values, selected) {
  return values.map(v => `<option${v === selected ? ' selected' : ''}>${v}</option>`).join('');
}
function toast(text) {
  clearTimeout(toastTimer);
  $('#toast').textContent = text;
  $('#toast').hidden = false;
  toastTimer = setTimeout(() => $('#toast').hidden = true, 3800);
}
async function api(path, body) {
  let response;
  try {
    response = await fetch(path, body ? {
      method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(body)
    } : {});
  } catch {
    throw new Error('LifeLink is unavailable. Check your connection and retry.');
  }
  const result = await response.json();
  if (!response.ok) throw new Error(result.error);
  return result;
}

function syncFilters() {
  $('#distance').innerHTML = '<option value="area">Locality only</option>' +
    data.radii.map(r => `<option value="${r}">Within ${r} km</option>`).join('') +
    '<option value="city">All Mumbai</option>';
  $('#distance').value = filters.radius || filters.scope;
  $('#group').innerHTML = '<option value="all">All blood groups</option>' + options(data.groups, filters.group);
  $('#area').innerHTML = Object.keys(data.areas).map(a =>
    `<option value="${a}"${a === filters.area ? ' selected' : ''}>${a}, Mumbai</option>`).join('');
}

async function refresh(sync = false) {
  const version = ++sequence;
  clearTimeout(refreshTimer);
  try {
    const next = await api('/api/donors?' + new URLSearchParams(filters));
    if (version !== sequence) return;
    const first = !data;
    const scroll = $('.map-list')?.scrollTop || 0;
    data = next;
    syncedAt = performance.now();
    if (sync || first) syncFilters();
    $('#failure').hidden = true;
    $('#register').disabled = false;
    render();
    if (!sync && $('.map-list')) $('.map-list').scrollTop = scroll;
    if (modal.open && profileId !== null) {
      if (donor(profileId)) showProfile(profileId);
      else modal.close();
    }
    const expiry = Math.min(...available().map(d => d.expires - data.now));
    if (!document.hidden) refreshTimer = setTimeout(() => refresh(), Math.min(30, expiry) * 1000);
  } catch (error) {
    if (version !== sequence) return;
    $('#failure').hidden = false;
    $('#register').disabled = true;
    $('#pending').hidden = true;
    pageNames.forEach(id => $('#view-' + id).hidden = true);
    modal.close();
    data = null;
    console.error(error);
  } finally {
    $('#loading').hidden = true;
  }
}

function render() {
  if (!data) return;
  const active = page();
  pageNames.forEach(id => {
    $('#view-' + id).hidden = id !== active;
    const nav = $(`[data-nav="${id}"]`);
    if (id === active) nav.setAttribute('aria-current', 'page');
    else nav.removeAttribute('aria-current');
  });
  const pending = data.requests.filter(r => r.status === 'Pending').length;
  $('#pending').hidden = !pending;
  $('#pending').textContent = `${pending} pending`;
  $('#pending').title = `${pending} pending ${pending === 1 ? 'request' : 'requests'}`;
  if (active === 'dashboard') {
    $('#stats').innerHTML = statistics();
    renderResults();
  }
  if (active === 'donors') renderDirectory();
  if (active === 'requests') renderRequests();
  if (active === 'analytics') renderAnalytics();
}

function statistics() {
  const active = available();
  const values = [
    ['users', 'red', 'Total donors', data.directory.length, 'donors'],
    ['pulse', 'green', 'Available now', active.length, 'available'],
    ['alert', 'orange', 'Active requests', data.requests.filter(r => openStatuses.includes(r.status)).length, 'requests'],
    ['pin', 'blue', 'Localities covered', new Set(active.map(d => d.area)).size, 'analytics']
  ];
  return values.map(([symbol, color, label, value, target]) =>
    `<button class="stat" data-action="stat" data-value="${target}">
      <span class="stat-icon ${color}">${icon(symbol)}</span>
      <span><strong>${value}</strong><span>${label}</span></span>
    </button>`).join('');
}

function badge(status) {
  return `<span class="badge ${status.toLowerCase()}">${status}</span>`;
}
function blood(d) {
  return `<span class="blood">${d.group}</span>`;
}
function requestButton(d) {
  return openRequest(d.id)
    ? `<button class="soft" data-action="track" data-id="${d.id}">${icon('clipboard')}Track request</button>`
    : `<button class="soft" data-action="request" data-id="${d.id}">${icon('send')}Simulate request</button>`;
}
function card(d) {
  return `<article class="card">
    <div class="identity">${blood(d)}
      <div><h3>${alias(d)}</h3><p>${icon('pin')}${d.area} <span>·</span> ${km(d)}</p></div>
      ${badge(d.status)}
    </div>
    ${countdown(d)}
    <div class="actions">
      <button data-action="profile" data-id="${d.id}">View profile</button>
      ${requestButton(d)}
    </div>
  </article>`;
}

function renderResults() {
  const matches = data.matches.slice();
  if ($('#sort').value === 'recent') matches.sort((a,b) => b.checked - a.checked);
  const radius = filters.radius;
  const city = filters.scope === 'city' && !radius;
  const group = filters.group === 'all' ? '' : filters.group + ' ';
  $('#result-heading').textContent = radius ? `${group}Donors within ${radius} km` : city ? `${group}Donors across Mumbai` :
    (group ? `${group}donors in ${filters.area}` : 'Available donors');
  $('#total').textContent = matches.length;
  $$('.switch button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.action === layout)));
  const widen = `<button class="link" data-action="expand">Search all Mumbai${group ? ' for ' + filters.group : ''} ${icon('arrow')}</button>`;
  const local = `<button class="link" data-action="local">Back to ${filters.area} only</button>`;
  let html = '';
  if (city || radius) html += `<div class="context">Distances from ${filters.area} centre ${local}</div>`;
  if (!matches.length) {
    html += `<div class="empty">${icon('search')}<h3>No available ${group}donors ${radius ? `within ${radius} km of ${filters.area}` : 'in ' + (city ? 'Mumbai' : filters.area)}</h3>
      <p>${city ? 'Contact the treating hospital or a licensed blood centre.' : 'Try a wider area with the same blood group filter.'}</p>
      ${city ? $('footer a').outerHTML : widen}</div>`;
  } else {
    if (layout === 'map') html += mapView(matches);
    const shown = layout === 'map' && mapFocus ? matches.filter(d => d.area === mapFocus) : matches;
    html += `<div class="cards">${shown.map(card).join('')}</div>`;
    if (!city) html += `<div class="more">${widen}</div>`;
  }
  $('#results').innerHTML = html;
}

function availabilityButton(d) {
  if (d.status === 'Available') {
    return `<button data-action="pause" data-id="${d.id}">${icon('pause')}Pause</button>`;
  }
  return `<button class="soft" data-action="check_in" data-id="${d.id}">${icon('pulse')}Check in for 2 hours</button>`;
}

function renderDirectory() {
  const query = $('#find').value.trim().toLowerCase(), status = $('#availability').value;
  const rows = data.directory.filter(d =>
    (status === 'all' || status === d.status) &&
    [d.alias, d.group, d.area].some(v => v.toLowerCase().includes(query)));
  $('#directory').innerHTML = rows.map(d => `<article class="row">
    <div class="identity">${blood(d)}<div><h3>${alias(d)}</h3><p>${d.area}, Mumbai</p></div></div>
    <div class="state">${badge(d.status)}<small>${d.expires ? Math.ceil((d.expires - data.now)/60) + ' min left' : 'Hidden from search'}</small></div>
    <div class="actions"><button data-action="profile" data-id="${d.id}">View profile</button>${availabilityButton(d)}</div>
  </article>`).join('') || '<p class="empty">No profiles match these filters.</p>';
}

function formatDate(value) {
  return new Date(value + 'T00:00:00Z').toLocaleDateString('en-GB',
    {day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC'});
}

function renderRequests() {
  const all = data.requests;
  const lists = {All: all, Active: all.filter(r => openStatuses.includes(r.status)),
    History: all.filter(r => !openStatuses.includes(r.status))};
  $('#request-filters').innerHTML = Object.entries(lists).map(([label, items]) =>
    `<button data-action="tab" data-value="${label}" aria-pressed="${requestFilter === label}">${label} (${items.length})</button>`).join('');
  $('#request-list').innerHTML = lists[requestFilter].map(r => {
    const d = donor(r.donor_id);
    const actions = r.status === 'Pending' ? [['Accepted','Accept'], ['Declined','Decline'], ['Cancelled','Cancel']] :
      r.status === 'Accepted' ? [['Closed','Close request'], ['Cancelled','Cancel']] : [];
    return `<article id="request-${r.id}" class="row request-row">
      <div class="identity">${blood(d)}<div><h3>${alias(d)} · #${r.id}</h3>
        <p>${r.area}, Mumbai · Simulated</p></div></div>
      <div class="request-details">
        <strong>${r.hospital}</strong>
        <span>${r.units} ${r.units === 1 ? 'unit' : 'units'} · ${r.urgency}</span>
        <span>Required ${formatDate(r.required_date)}</span>
      </div>
      <div class="state">${badge(r.status)}<small>Updated ${ago(r.updated_at)}</small></div>
      <div class="actions">${actions.map(([value, label], i) =>
        `<button class="${i ? '' : 'soft'}" data-action="status" data-id="${r.id}" data-value="${value}">${label}</button>`).join('')}</div>
    </article>`;
  }).join('') || '<p class="empty">No requests in this view.</p>';
}

function dialog(title, html, id = null) {
  profileId = id;
  $('#dialog-body').innerHTML = `<h2 id="modal-title">${title}</h2>${html}<p id="dialog-error" role="alert" hidden></p>`;
  if (!modal.open) modal.showModal();
}

function showProfile(id) {
  const d = donor(id);
  const active = d.status === 'Available';
  const fromSearch = page() === 'dashboard' && data.matches.some(m => m.id === id);
  const locality = filters.scope === 'area' ? 'Same locality' : filters.radius ? 'Nearby locality' : 'Mumbai locality';
  const distance = d.distance < 0.05 ? 'At the search centre' : `About ${km(d)} from ${filters.area} centre`;
  const reasons = fromSearch ? `<div class="reasons"><h3>Why this donor matches</h3>
    <p>${icon('check')}${filters.group === 'all' ? 'All blood groups selected' : 'Exact blood group match'} · ${d.group}</p>
    <p>${icon('check')}${locality} · ${d.area}, Mumbai</p>
    <p>${icon('check')}${distance}${filters.radius ? ` · Within ${filters.radius} km` : ''}</p>
    <p>${icon('check')}Available now · Checked in within two hours</p>
    <small>Haversine distances are straight-line estimates based on fictional locations.</small>
  </div>` : '';
  dialog('Donor profile', `<div class="identity">${blood(d)}
      <div><h3>${alias(d)}</h3><p>${icon('pin')}${d.area}, Mumbai</p></div>${badge(d.status)}</div>
    ${active ? countdown(d) : '<p class="last">Hidden from donor search</p>'}
    ${reasons}
    <p class="sub">Fictional donor. Only licensed blood centres can assess eligibility and compatibility.</p>
    <div class="actions">${availabilityButton(d)}${active ? requestButton(d) : ''}</div>`, id);
}

function registerForm() {
  dialog('Register donor', `<p class="sub">Use a fictional alias. Do not enter real names, phone numbers or addresses.</p>
    <form id="registration">
      <label>Donor alias<input name="alias" type="text" required minlength="2" maxlength="30" autocomplete="off" placeholder="e.g. Riya K."></label>
      <div class="split">
        <label>Blood group<select name="group" required><option value="">Select group</option>${options(data.groups)}</select></label>
        <label>Mumbai locality<select name="area">${options(Object.keys(data.areas), filters.area)}</select></label>
      </div>
      <label class="consent"><input name="consent" type="checkbox" required>
        <span>I consent to displaying this fictional alias, blood group, locality and availability in this demo. I can pause at any time.</span></label>
      <button class="primary">Register &amp; check in for 2 hours</button>
    </form>`);
  $('#registration input').focus();
}

function requestForm(id) {
  const choices = available().filter(d => !openRequest(d.id));
  const selected = id && choices.find(d => d.id === id);
  const input = selected ?
    `<input type="hidden" name="donor" value="${id}"><div class="identity">${blood(selected)}<div><h3>${alias(selected)}</h3><p>${selected.area}, Mumbai</p></div></div>` :
    `<label>Available donor<select name="donor" required><option value="">Choose a donor</option>
      ${choices.map(d => `<option value="${d.id}">${d.group} · ${alias(d)} · ${d.area}</option>`).join('')}
    </select></label>`;
  dialog('Emergency blood request', `<p class="notice">${icon('info')}Simulation only. This will not contact a donor or an emergency service.</p>
    ${choices.length ? `<form id="request-form">${input}
      <label>Fictional hospital<select name="hospital" required>${options(data.hospitals)}</select></label>
      <div class="split">
        <label>Mumbai locality<select name="area" required>${options(Object.keys(data.areas), filters.area)}</select></label>
        <label>Required units<input name="units" type="number" min="1" max="99" step="1" required value="1"></label>
      </div>
      <div class="split">
        <label>Urgency level<select name="urgency" required>${options(data.urgencies, 'Urgent')}</select></label>
        <label>Required date<input type="date" name="required_date" min="${data.today}" value="${data.today}" required></label>
      </div>
      <button class="primary">${icon('send')}Send simulated request</button>
    </form>` : '<p>No available donors without an open request. Check in a donor to continue.</p>'}`);
}

async function change(path, payload, message, after) {
  if (busy) return;
  busy = true;
  try {
    const result = await api(path, payload);
    modal.close();
    const reset = path === '/api/reset';
    if (reset || path === '/api/register') {
      filters = {group: payload.group || 'all', area: payload.area || 'Dadar', scope: 'area'};
      if (reset) {
        $('#sort').value = 'distance';
        $('#find').value = '';
        $('#availability').value = 'all';
        requestFilter = 'All';
        window.scrollTo(0,0);
      }
      layout = 'cards';
      mapFocus = '';
      location.hash = 'dashboard';
    }
    await refresh(reset || path === '/api/register');
    if (data && after) after(result);
    toast(message);
  } catch (error) {
    if (modal.open) {
      $('#dialog-error').textContent = error.message;
      $('#dialog-error').hidden = false;
    } else {
      toast(error.message);
      await refresh();
    }
  } finally {
    busy = false;
  }
}

function track(id) {
  modal.close();
  requestFilter = 'All';
  location.hash = 'requests';
  render();
  const row = $('#request-' + id);
  if (!row) return;
  row.scrollIntoView({block: 'center'});
  row.classList.add('highlight');
}

async function runSearch(scope) {
  const selection = scope === 'form' ? $('#distance').value : scope;
  const group = scope === 'form' ? $('#group').value : filters.group;
  const area = scope === 'form' ? $('#area').value : filters.area;
  filters = {group, area, scope: selection === 'area' ? 'area' : 'city'};
  if (data.radii.includes(Number(selection))) filters.radius = Number(selection);
  mapFocus = '';
  await refresh(true);
  if (data && (scope !== 'form' || window.innerWidth < 700)) {
    $('#view-dashboard .section-bar').scrollIntoView({block:'start'});
  }
}

document.addEventListener('submit', event => {
  event.preventDefault();
  const form = event.target;
  const params = new FormData(form);
  if (form.id === 'search') runSearch('form');
  if (form.id === 'registration') {
    const payload = {alias: params.get('alias'), group: params.get('group'),
      area: params.get('area'), consent: params.has('consent')};
    change('/api/register', payload, 'Donor registered and checked in for two hours.');
  }
  if (form.id === 'request-form') {
    const payload = Object.fromEntries(params);
    payload.donor = Number(payload.donor);
    payload.units = Number(payload.units);
    change('/api/requests', payload,
      'Simulated request created. No message was sent.', result => track(result.id));
  }
});

document.addEventListener('click', event => {
  const button = event.target.closest('[data-action]');
  if (!button) return;
  const {action, value} = button.dataset;
  const id = Number(button.dataset.id);
  if (action === 'retry') return refresh(true);
  if (!data) return;
  switch (action) {
    case 'register': registerForm(); break;
    case 'reset':
      dialog('Reset this demo?', '<p class="sub">This clears registrations and simulated requests in this browser session and restores the 32 sample donors with fresh check-ins.</p><div class="actions"><button data-action="close">Cancel</button><button class="primary" data-action="confirm-reset">Reset demo</button></div>');
      break;
    case 'confirm-reset': change('/api/reset', {confirm:true}, 'Demo data restored.'); break;
    case 'close': modal.close(); break;
    case 'profile': showProfile(id); break;
    case 'request': requestForm(id); break;
    case 'new-request': requestForm(); break;
    case 'track': track(openRequest(id).id); break;
    case 'pause':
    case 'check_in':
      change('/api/availability', {id, action},
        action === 'pause' ? 'Donor paused and hidden from search.' : 'Checked in for two hours.');
      break;
    case 'status':
      change('/api/requests/status', {id, status:value}, 'Simulated request ' + value.toLowerCase() + '.');
      break;
    case 'stat':
      $('#find').value = '';
      $('#availability').value = value === 'available' ? 'Available' : 'all';
      requestFilter = value === 'requests' ? 'Active' : 'All';
      location.hash = value === 'available' ? 'donors' : value;
      break;
    case 'tab': requestFilter = value; renderRequests(); break;
    case 'cards':
    case 'map': layout = action; mapFocus = ''; renderResults(); break;
    case 'focus': mapFocus = value === mapFocus ? '' : value; renderResults(); break;
    case 'expand': runSearch('city'); break;
    case 'local': runSearch('area'); break;
  }
});

$('#find').addEventListener('input', renderDirectory);
$('#availability').addEventListener('change', renderDirectory);
$('#distance').addEventListener('change', () => runSearch('form'));
$('#sort').addEventListener('change', renderResults);
window.addEventListener('hashchange', () => {
  modal.close();
  render();
  window.scrollTo(0, 0);
});
document.addEventListener('visibilitychange', () => {
  if (document.hidden) clearTimeout(refreshTimer);
  else if (!busy) refresh();
});

// Locality centres only. Lines lead to keyboard-accessible labels on the sides
// of a schematic map so adjacent neighbourhoods never obscure each other.
function mapView(matches) {
  const left = ['Andheri', 'Bandra', 'Mahim', 'Dadar', 'Worli', 'Colaba'];
  const right = ['Powai', 'Kurla', 'Chembur', 'Matunga', 'Parel', 'Byculla'];
  let lines = '', buttons = '';
  if (!matches.some(d => d.area === mapFocus)) mapFocus = '';
  for (const area of Object.keys(data.areas)) {
    const [lat, lon] = data.areas[area];
    const x = 208 + (lon - 72.84) * 1600;
    const y = 410 - (lat - 18.897) * 1680;
    const west = left.includes(area);
    const yLabel = (west ? [41,112,160,207,268,392] : [44,104,152,206,254,307])[
      (west ? left : right).indexOf(area)];
    const count = matches.filter(d => d.area === area).length;
    const active = count && (!mapFocus || mapFocus === area);
    const color = active ? '#df163b' : '#93a0b4';
    lines += `<path d="M${x},${y} L${west ? 148 : 365},${yLabel} H${west ? 117 : 402}" stroke="${color}" stroke-width="1.5" fill="none"/>
      <circle cx="${x}" cy="${y}" r="${active ? 6 : 3}" fill="${color}" stroke="white" stroke-width="2"/>`;
    buttons += `<button class="map-label ${west ? 'west' : 'east'}" style="top:${yLabel/4.4}%"
      data-action="focus" data-value="${area}" aria-pressed="${mapFocus === area}" ${count ? '' : 'disabled'}>
      ${area}${count ? `<b>${count}</b>` : ''}</button>`;
  }
  const chosen = mapFocus ? matches.filter(d => d.area === mapFocus) : matches;
  return `<div class="map-panel">
    <div class="map-canvas">
      <svg viewBox="0 0 520 440" preserveAspectRatio="none" aria-hidden="true">
        <defs>
          <pattern id="street" width="28" height="33" patternUnits="userSpaceOnUse" patternTransform="rotate(28)">
            <rect width="28" height="33" fill="#f8f7f2"/>
            <path d="M0 0H28V33H0Z" stroke="#eaece3" stroke-width="3" fill="none"/>
          </pattern>
        </defs>
        <path fill="url(#street)" stroke="#c8ddd6" stroke-width="2" d="M178 0H520V440H414L401 324L370 257L414 191L359 151L339 206L295 197L277 165L259 191L253 242L214 258L224 300L210 359L169 410L151 395L178 344L158 292L180 280L158 228L190 218L202 168L166 141L175 98L165 52Z"/>
        <g stroke="white" fill="none" stroke-width="5"><path d="M212 0L230 49L203 124L213 183L204 227L209 264L202 305L192 345L164 392"/>
        <path d="M333 0L315 42L280 117L299 155L237 194L177 228M176 84L300 79M209 126L312 141M190 294L210 268L229 228L219 200L240 110L267 0"/></g>
        <path fill="#c9e5d3" d="M250 0H354L326 37L297 26L270 64L248 51ZM315 178L338 154L348 165L334 196Z"/>
        <path fill="#d8eaf6" d="M292 42L310 32L324 44L306 55Z"/>
        ${lines}
      </svg>${buttons}
    </div>
    <div class="map-info"><h3>${mapFocus || 'Mumbai'} · ${chosen.length} ${chosen.length === 1 ? 'donor' : 'donors'}</h3>
      <p>Select a highlighted locality to filter the cards below. This offline map shows approximate locality centres only.</p>
      ${mapFocus ? '<button class="link" data-action="focus" data-value="">Clear map filter</button>' : ''}
      ${filters.scope === 'area' || filters.radius ? `<button class="link" data-action="expand">Search all Mumbai ${icon('arrow')}</button>` : ''}
      <div class="map-list">${chosen.map(d => `<button data-action="profile" data-id="${d.id}">${blood(d)}${alias(d)}<small>${km(d)}</small></button>`).join('')}</div>
    </div>
  </div>`;
}

function renderAnalytics() {
  const visible = available();
  function chart(title, field, values) {
    const counts = values.map(value => {
      const total = data.directory.filter(d => d[field] === value).length;
      const count = visible.filter(d => d[field] === value).length;
      return {value, total, count};
    });
    const max = Math.max(...counts.map(c => c.total), 1);
    return `<div class="chart"><h2>${title}</h2>
      <div class="legend"><span>Available</span><span>Registered</span></div>
      ${counts.map(c => `<div class="bar-row"><span>${c.value}</span><div>
        <div class="bar" style="width:${100*c.total/max}%"><div style="width:${100*c.count/(c.total || 1)}%"></div></div>
      </div><span><b>${c.count}</b> / ${c.total}</span></div>`).join('')}
    </div>`;
  }
  $('#charts').innerHTML = `<div class="stats">${statistics()}</div>
    <div class="availability-summary">
      <span>Overall donor availability</span><strong>${data.availability_percent}%</strong>
      <progress aria-label="Overall donor availability" value="${data.availability_percent}" max="100"></progress>
      <small>${visible.length} of ${data.directory.length} donors</small>
    </div>
    <div class="plots">${chart('Blood groups','group',data.groups)}
      ${chart('Mumbai localities','area',Object.keys(data.areas))}</div>`;
}

refresh(true);
