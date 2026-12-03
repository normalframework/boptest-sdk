'use strict';

const $ = (id) => document.getElementById(id);
const storage = {
  get(key) { try { return localStorage.getItem(key); } catch { return null; } },
  set(key, value) { try { localStorage.setItem(key, value); } catch { /* Keep the viewer usable without storage. */ } },
};

function setTheme(theme, persist = true) {
  document.documentElement.dataset.theme = theme;
  $('themeToggle').textContent = theme === 'dark' ? '☾ dark' : '☀ light';
  $('themeToggle').setAttribute('aria-label', `Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`);
  if (persist) storage.set('openfdd-ui-theme', theme);
}

function addSource(container, filename, text) {
  const disclosure = document.createElement('details');
  disclosure.className = 'source-card';
  const title = document.createElement('summary');
  title.textContent = filename;
  const code = document.createElement('pre');
  code.textContent = text;
  disclosure.append(title, code);
  container.append(disclosure);
}

function setupTabs() {
  const tabs = [...document.querySelectorAll('[role="tab"]')];
  for (const tab of tabs) {
    tab.addEventListener('click', () => {
      for (const candidate of tabs) {
        const active = candidate === tab;
        candidate.setAttribute('aria-selected', String(active));
        $(candidate.getAttribute('aria-controls')).hidden = !active;
      }
    });
  }
}

async function loadSources() {
  const status = $('loadStatus');
  try {
    const [sourceResponse, provenanceResponse] = await Promise.all([
      fetch('/algorithm-assets/sources.json', { cache: 'no-store' }),
      fetch('/algorithm-assets/provenance.json', { cache: 'no-store' }),
    ]);
    if (!sourceResponse.ok || !provenanceResponse.ok) throw new Error('Source assets could not be loaded.');
    const sources = await sourceResponse.json();
    const provenance = await provenanceResponse.json();
    if (!sources || !provenance || typeof sources !== 'object' || typeof provenance !== 'object') {
      throw new Error('Source asset manifest is invalid.');
    }

    const modelica = $('modelicaSources');
    for (const name of ['SingleZoneLab.mo', 'WrappedSingleZone.mo']) {
      if (typeof sources[name] === 'string') addSource(modelica, name, sources[name]);
    }
    const g36 = $('g36Sources');
    const g36Name = 'Buildings.Controls.OBC.ASHRAE.G36.ThermalZones.ControlLoops.mo';
    if (typeof sources[g36Name] === 'string') addSource(g36, g36Name, sources[g36Name]);
    const plain = $('plainSources');
    if (typeof sources['ThermostatHysteresis.mo'] === 'string') {
      addSource(plain, 'ThermostatHysteresis.mo', sources['ThermostatHysteresis.mo']);
    }
    if (!modelica.children.length || !g36.children.length || !plain.children.length) {
      throw new Error('A required Modelica source file is missing.');
    }

    const license = document.createElement('a');
    license.href = '/algorithm-assets/Buildings-legal.html';
    license.textContent = 'Buildings Library license';
    license.target = '_blank';
    license.rel = 'noopener';
    const upstream = document.createElement('a');
    upstream.href = String(provenance.diagram_url || 'https://simulationresearch.lbl.gov/modelica/');
    upstream.textContent = 'upstream G36 diagram';
    upstream.target = '_blank';
    upstream.rel = 'noopener';
    const about = $('aboutBody');
    const identity = document.createElement('p');
    identity.textContent = `Modelica Buildings ${provenance.buildings_version || 'unknown'} · ${provenance.diagram_kind || 'static source diagram'}.`;
    const sourceInfo = document.createElement('p');
    sourceInfo.textContent = `Source member: ${provenance.source_member || 'not recorded'} · archive SHA-256: ${provenance.archive_sha256 || 'not recorded'} · diagram SHA-256: ${provenance.diagram_sha256 || 'not recorded'}.`;
    const hashes = document.createElement('p');
    hashes.textContent = `Source SHA-256: ${Object.entries(provenance.source_sha256 || {}).map(([name, hash]) => `${name} ${hash}`).join(' · ') || 'not recorded'}. ${provenance.note || ''}`;
    about.replaceChildren(identity, sourceInfo, hashes, license, document.createTextNode(' · '), upstream);
  } catch (error) {
    status.textContent = `Could not load algorithm sources: ${error.message}`;
    status.classList.add('fault');
  }
}

const savedTheme = storage.get('openfdd-ui-theme');
const systemTheme = window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
setTheme(savedTheme === 'dark' || savedTheme === 'light' ? savedTheme : systemTheme, false);
$('themeToggle').addEventListener('click', () => {
  setTheme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark');
});
$('nativeImage').addEventListener('error', () => {
  $('loadStatus').textContent = 'Could not load the G36 block diagram image.';
  $('loadStatus').classList.add('fault');
});
setupTabs();
loadSources();
