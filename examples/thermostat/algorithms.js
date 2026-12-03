'use strict';

const $ = (id) => document.getElementById(id);
const storage = {
  get(key) { try { return localStorage.getItem(key); } catch { return null; } },
  set(key, value) { try { localStorage.setItem(key, value); } catch { /* Page remains usable without storage. */ } },
};

function setTheme(theme, persist = true) {
  document.documentElement.dataset.theme = theme;
  $('themeToggle').textContent = theme === 'dark' ? '☾ dark' : '☀ light';
  $('themeToggle').setAttribute('aria-label', `Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`);
  if (persist) storage.set('openfdd-ui-theme', theme);
}

function sourceCard(container, name, source) {
  const details = document.createElement('details');
  details.className = 'source-card';
  const summary = document.createElement('summary');
  summary.textContent = name;
  const pre = document.createElement('pre');
  pre.textContent = source;
  details.append(summary, pre);
  container.append(details);
}

function tabBehavior() {
  const tabs = [...document.querySelectorAll('[role="tab"]')];
  for (const tab of tabs) {
    tab.addEventListener('click', () => {
      for (const other of tabs) {
        const selected = other === tab;
        other.setAttribute('aria-selected', String(selected));
        document.getElementById(other.getAttribute('aria-controls')).hidden = !selected;
      }
    });
  }
}

async function loadAssets() {
  const status = $('loadStatus');
  try {
    const [sourceResponse, provenanceResponse] = await Promise.all([
      fetch('/algorithm-assets/sources.json', { cache: 'no-store' }),
      fetch('/algorithm-assets/provenance.json', { cache: 'no-store' }),
    ]);
    if (!sourceResponse.ok || !provenanceResponse.ok) throw new Error('Source manifest or provenance file could not be loaded.');
    const sources = await sourceResponse.json();
    const provenance = await provenanceResponse.json();
    if (!sources || typeof sources !== 'object' || !provenance || typeof provenance !== 'object') {
      throw new Error('Algorithm assets have an invalid manifest format.');
    }

    const assembly = $('assemblySources');
    for (const name of ['SingleZoneLab.mo', 'WrappedSingleZone.mo']) {
      if (typeof sources[name] === 'string') sourceCard(assembly, name, sources[name]);
    }
    const plain = $('plainSources');
    for (const name of ['ThermostatHysteresis.mo', 'SingleZoneLab.mo']) {
      if (typeof sources[name] === 'string') sourceCard(plain, name, sources[name]);
    }
    const g36 = $('g36Sources');
    const key = 'Buildings.Controls.OBC.ASHRAE.G36.ThermalZones.ControlLoops.mo';
    if (typeof sources[key] === 'string') sourceCard(g36, key, sources[key]);
    if (!assembly.children.length || !plain.children.length || !g36.children.length) {
      throw new Error('One or more Modelica source files are missing from the package.');
    }

    const version = String(provenance.buildings_version || 'unknown');
    const sourceMember = String(provenance.source_member || 'upstream source member not recorded');
    const diagramHash = String(provenance.diagram_sha256 || 'not recorded');
    const paragraph = document.createElement('span');
    paragraph.textContent = `Modelica Buildings ${version} · source archive member ${sourceMember} · diagram SHA-256 ${diagramHash}. `;
    const license = document.createElement('a');
    license.href = '/algorithm-assets/Buildings-legal.html';
    license.textContent = 'Buildings Library license';
    license.target = '_blank';
    license.rel = 'noopener';
    const official = document.createElement('a');
    official.href = String(provenance.diagram_url || 'https://simulationresearch.lbl.gov/modelica/');
    official.textContent = 'upstream diagram source';
    official.target = '_blank';
    official.rel = 'noopener';
    $('g36Provenance').replaceChildren(paragraph, license, document.createTextNode(' · '), official);
    status.textContent = `Source files loaded. Viewer profile: ${provenance.note || 'configured sources only; remote FMU identity is not established.'}`;
  } catch (error) {
    status.textContent = `Algorithm source loading failed: ${error.message}`;
    status.classList.add('fault');
  }
}

const savedTheme = storage.get('openfdd-ui-theme');
const systemTheme = window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
setTheme(savedTheme === 'dark' || savedTheme === 'light' ? savedTheme : systemTheme, false);
$('themeToggle').addEventListener('click', () => setTheme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark'));
$('nativeImage').addEventListener('error', () => {
  $('loadStatus').textContent = 'Native G36 diagram asset could not be loaded.';
  $('loadStatus').classList.add('fault');
});
tabBehavior();
loadAssets();
