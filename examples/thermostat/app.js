'use strict';

const $ = (id) => document.getElementById(id);
const CASE = window.BOPTEST_TESTCASE;
const POINTS = CASE?.points;
const model = {
  id: null,
  inputs: null,
  measurements: null,
  time: null,
  defaultHeat: null,
  defaultCool: null,
  overrideActive: false,
  releaseFailure: null,
  busy: false,
  uncertain: false,
  starting: false,
  cancelStart: false,
  phase: 'idle',
  displayUnit: 'C',
  targetK: null,
  snapshot: null,
};

$('modelName').textContent = CASE?.label ?? 'MODEL';
model.autoRunning = false;
model.runTimer = null;
model.stopRequested = false;
const dots = Array.from({ length: 60 }, (_, index) => {
  const dot = document.createElement('span');
  dot.className = 'step-dot';
  dot.title = `Minute ${index + 1} of the simulation hour`;
  $('stepDots').append(dot);
  return dot;
});
function showSteps(pending = false) {
  const minutes = model.time === null ? 0 : Math.floor(model.time / 60);
  dots.forEach((dot, index) => {
    dot.classList.toggle('active', minutes > 0 && index === (minutes - 1) % 60);
    dot.classList.toggle('pending', pending && index === minutes % 60);
  });
  $('stepProgress').textContent = `${minutes} completed minute steps${pending ? ' · next step requested' : ''}`;
}
function cancelRun() {
  model.autoRunning = false;
  clearTimeout(model.runTimer);
  model.runTimer = null;
}
async function run() {
  if (model.autoRunning || model.busy || !model.id || model.uncertain) return;
  model.autoRunning = true;
  async function next() {
    if (!model.autoRunning) return;
    const ok = await step();
    if (!ok) cancelRun();
    if (model.autoRunning) model.runTimer = setTimeout(next, 1000);
    setBusy(model.busy);
  }
  await next();
}

function storageGet(key) { try { return localStorage.getItem(key); } catch { return null; } }
function storageSet(key, value) { try { localStorage.setItem(key, value); } catch { /* Keep this tab usable if storage is blocked. */ } }
function initPreferences() {
  const savedTheme = storageGet('openfdd-ui-theme');
  const preferred = window.matchMedia?.('(prefers-color-scheme: light)').matches ? 'light' : 'dark';
  applyTheme(savedTheme === 'light' || savedTheme === 'dark' ? savedTheme : preferred, false);
  model.displayUnit = storageGet('openfdd-units') === 'si' ? 'C' : 'F';
  updateUnitButton();
}
function applyTheme(theme, save = true) {
  document.documentElement.dataset.theme = theme;
  const button = $('themeToggle');
  button.textContent = theme === 'dark' ? '☾ dark' : '☀ light';
  button.setAttribute('aria-label', `Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`);
  button.setAttribute('aria-pressed', String(theme === 'light'));
  if (save) storageSet('openfdd-ui-theme', theme);
}
function updateUnitButton() {
  $('unitToggle').textContent = model.displayUnit === 'C' ? '°C' : '°F';
  $('unitToggle').setAttribute('aria-label', `Switch temperature units to °${model.displayUnit === 'C' ? 'F' : 'C'}`);
  $('unitToggle').setAttribute('aria-pressed', String(model.displayUnit === 'F'));
  $('setpointNote').textContent = `°${model.displayUnit} · cooling setpoint is +${model.displayUnit === 'C' ? '6°C' : '10.8°F'}`;
  refreshSetpointDisplay();
  refreshSnapshotDisplay();
}
function kelvinToDisplay(kelvin) { return model.displayUnit === 'C' ? kelvin - 273.15 : (kelvin - 273.15) * 9 / 5 + 32; }
function displayToKelvin(value) { return model.displayUnit === 'C' ? value + 273.15 : (value - 32) * 5 / 9 + 273.15; }
function displayPrecision() { return model.displayUnit === 'C' ? 1 : 2; }
function formatTemperature(kelvin) { return `${kelvinToDisplay(kelvin).toFixed(displayPrecision())}°${model.displayUnit}`; }
function refreshSnapshotDisplay() {
  const s = model.snapshot;
  if (!s) return;
  $('temperature').textContent = formatTemperature(s.temperature);
}
function refreshSetpointDisplay() {
  if (model.targetK === null || !model.inputs) return;
  const bounds = setpointBounds();
  $('setpoint').min = kelvinToDisplay(bounds.minimum).toFixed(displayPrecision());
  $('setpoint').max = kelvinToDisplay(bounds.maximum).toFixed(displayPrecision());
  $('setpoint').step = model.displayUnit === 'C' ? '0.1' : '0.18';
  $('setpoint').value = kelvinToDisplay(model.targetK).toFixed(displayPrecision());
}
initPreferences();

function validateConfig() {
  const testcase = /^[A-Za-z][A-Za-z0-9_]*$/;
  const pointName = /^[A-Za-z][A-Za-z0-9_]*$/;
  if (!CASE || !testcase.test(CASE.testcase) || !POINTS) {
    throw new Error('Thermostat testcase configuration is invalid.');
  }
  for (const key of ['zoneTemperature', 'heatingSetpoint', 'heatingActivation', 'heatingAppliedSetpoint']) {
    if (typeof POINTS[key] !== 'string' || !pointName.test(POINTS[key])) {
      throw new Error(`Thermostat binding ${key} is invalid.`);
    }
  }
  for (const key of ['internalHeatingRequest', 'internalCoolingRequest']) {
    if (typeof POINTS[key] !== 'string' || !pointName.test(POINTS[key])) {
      throw new Error(`Thermostat binding ${key} is invalid.`);
    }
  }
  if (POINTS.coolingSetpoint && (typeof POINTS.coolingAppliedSetpoint !== 'string'
      || !pointName.test(POINTS.coolingAppliedSetpoint))) {
    throw new Error('Cooling applied-setpoint readback binding is invalid.');
  }
  const temperatureUnits = [
    POINTS.zoneTemperatureUnit,
    POINTS.heatingSetpointUnit,
    POINTS.heatingAppliedSetpointUnit,
    ...(POINTS.coolingSetpoint ? [POINTS.coolingSetpointUnit, POINTS.coolingAppliedSetpointUnit] : []),
  ];
  if (temperatureUnits.some((unit) => unit !== 'K')) {
    throw new Error('All configured thermostat temperature points must use K; display units are converted locally.');
  }
  if (POINTS.coolingSetpoint && (!POINTS.coolingActivation || !Number.isFinite(POINTS.deadbandK) || POINTS.deadbandK <= 0)) {
    throw new Error('Cooling thermostat binding needs an activation point and positive temperature deadband.');
  }
  for (const [point, unit, threshold] of [
    [POINTS.heatingPower, POINTS.heatingFeedbackExpectedUnit, POINTS.heatingActiveAbove],
    [POINTS.coolingPower, POINTS.coolingFeedbackExpectedUnit, POINTS.coolingActiveAbove],
  ]) {
    if (point && (typeof unit !== 'string' || !Number.isFinite(threshold) || threshold < 0)) {
      throw new Error('HVAC state feedback needs a declared unit and active threshold.');
    }
  }
  if (!Number.isFinite(CASE.echoToleranceK) || CASE.echoToleranceK <= 0) {
    throw new Error('Thermostat echo tolerance must be positive.');
  }
}

function setStatus(text, kind = '') {
  $('status').textContent = text;
  $('status').className = `state ${kind}`;
  $('connection').textContent = kind === 'ok' ? 'CONNECTED' : kind === 'error' ? 'FAULT' : 'DISCONNECTED';
  $('connection').className = `badge ${kind === 'ok' ? 'connected' : ''}`;
}

function unwrap(value) {
  return value && typeof value === 'object' && Object.hasOwn(value, 'payload') ? value.payload : value;
}

function wireNumber(value) {
  return typeof value === 'number' && Number.isFinite(value) ? value : null;
}

function metadataNumber(value) {
  if (typeof value === 'number' && Number.isFinite(value)) return value;
  if (typeof value === 'string' && value.trim() !== '' && Number.isFinite(Number(value))) return Number(value);
  return null;
}

function near(actual, expected, tolerance) {
  return wireNumber(actual) !== null && wireNumber(expected) !== null && Math.abs(actual - expected) <= tolerance;
}

function commandC() {
  const value = $('setpoint').value;
  if (value.trim() === '') return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

function stepValue(value) {
  if (wireNumber(value) !== null) return value;
  if (value && typeof value === 'object' && wireNumber(value.step) !== null) return value.step;
  return null;
}

async function api(path, method = 'GET', body, timeout = 20000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeout);
  try {
    const response = await fetch(`/boptest${path}`, {
      method,
      headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: controller.signal,
      cache: 'no-store',
    });
    const raw = await response.text();
    if (!response.ok) {
      let detail = raw;
      try { detail = JSON.stringify(JSON.parse(raw)); } catch { /* Keep upstream text response. */ }
      const error = new Error(`BOPTEST HTTP ${response.status}: ${String(detail).slice(0, 180)}`);
      error.httpStatus = response.status;
      throw error;
    }
    if (!raw) return { httpStatus: response.status };
    try {
      const data = JSON.parse(raw);
      if (data && typeof data === 'object' && 'status' in data && Number(data.status) !== 200) {
        const error = new Error(`BOPTEST ${data.status}: ${data.message || 'request failed'}`);
        error.boptestStatus = data.status;
        throw error;
      }
      return data;
    } catch (error) {
      if (error instanceof SyntaxError) return { httpStatus: response.status, text: raw };
      throw error;
    }
  } catch (error) {
    if (error.name === 'AbortError') {
      const timeoutError = new Error('Request timed out; its operation may have applied. No retry was sent.');
      timeoutError.uncertain = true;
      throw timeoutError;
    }
    throw error;
  } finally {
    clearTimeout(timer);
  }
}

function setBusy(busy) {
  model.busy = busy;
  $('start').disabled = busy || Boolean(model.id) || model.uncertain;
  $('step').disabled = busy || !model.id || model.uncertain || model.phase !== 'running';
  $('stop').disabled = (busy && !model.starting && model.phase !== 'advancing') || (!model.id && !model.starting);
  $('run').disabled = busy || model.autoRunning || !model.id || model.uncertain || model.phase !== 'running';
  $('step').disabled ||= model.autoRunning;
  $('setpoint').disabled = busy || !model.id || model.uncertain || model.phase !== 'running';
}

function blankSample() {
  model.snapshot = null;
  $('temperature').textContent = '—.-°';
  $('modeltime').textContent = 'MODEL TIME · unavailable';
  $('hvac').textContent = 'HVAC · unavailable';
  showSteps();
}

function render(sample) {
  const time = wireNumber(sample?.time);
  const temperature = wireNumber(sample?.[POINTS.zoneTemperature]);
  const heat = POINTS.heatingPower ? wireNumber(sample?.[POINTS.heatingPower]) : null;
  const cool = POINTS.coolingPower ? wireNumber(sample?.[POINTS.coolingPower]) : null;
  if (time === null || temperature === null) throw new Error('BOPTEST response is missing a finite time or configured room temperature.');
  if (POINTS.heatingPower && heat === null) throw new Error('BOPTEST response is missing finite heating feedback.');
  if (POINTS.coolingPower && cool === null) throw new Error('BOPTEST response is missing finite cooling feedback.');
  const heatRequest = POINTS.internalHeatingRequest ? wireNumber(sample?.[POINTS.internalHeatingRequest]) : null;
  const coolRequest = POINTS.internalCoolingRequest ? wireNumber(sample?.[POINTS.internalCoolingRequest]) : null;
  if (POINTS.internalHeatingRequest && heatRequest === null) throw new Error('BOPTEST response is missing finite internal heating request.');
  if (POINTS.internalCoolingRequest && coolRequest === null) throw new Error('BOPTEST response is missing finite internal cooling request.');
  const appliedHeatSp = wireNumber(sample?.[POINTS.heatingAppliedSetpoint]);
  const appliedCoolSp = POINTS.coolingAppliedSetpoint ? wireNumber(sample?.[POINTS.coolingAppliedSetpoint]) : null;
  const appliedHeat = POINTS.heatingPower ? heat : null;
  const appliedCool = POINTS.coolingPower ? cool : null;

  model.time = time;
  model.snapshot = { time, temperature, appliedHeatSp, appliedCoolSp, heatRequest, coolRequest, appliedHeat, appliedCool };
  $('temperature').textContent = formatTemperature(temperature);
  $('modeltime').textContent = `MODEL TIME · ${Math.round(time)} s`;
  const heating = heat !== null && heat > POINTS.heatingActiveAbove;
  const cooling = cool !== null && cool > POINTS.coolingActiveAbove;
  $('hvac').textContent = heating && cooling ? 'HVAC · heat + cool'
    : heating ? 'HVAC · heating'
      : cooling ? 'HVAC · cooling'
        : 'HVAC · idle';
  showSteps();
}

function setpointBounds() {
  const heat = model.inputs?.[POINTS.heatingSetpoint];
  let minimum = metadataNumber(heat?.Minimum);
  let maximum = metadataNumber(heat?.Maximum);
  if (minimum === null || maximum === null || minimum >= maximum) {
    throw new Error('Heating setpoint metadata has invalid bounds.');
  }
  if (POINTS.coolingSetpoint) {
    const cool = model.inputs?.[POINTS.coolingSetpoint];
    const coolMinimum = metadataNumber(cool?.Minimum);
    const coolMaximum = metadataNumber(cool?.Maximum);
    if (coolMinimum === null || coolMaximum === null) throw new Error('Cooling setpoint metadata has invalid bounds.');
    minimum = Math.max(minimum, coolMinimum - POINTS.deadbandK);
    maximum = Math.min(maximum, coolMaximum - POINTS.deadbandK);
    if (minimum >= maximum) throw new Error('Configured thermostat range does not fit both model inputs.');
  }
  return { minimum, maximum };
}

function validateMetadata() {
  const p = POINTS;
  if (!model.inputs?.[p.heatingSetpoint] || !model.inputs?.[p.heatingActivation]) {
    throw new Error('This testcase has no configured heating command/activation pair.');
  }
  if (p.coolingSetpoint && (!model.inputs?.[p.coolingSetpoint] || !model.inputs?.[p.coolingActivation])) {
    throw new Error('This testcase has no configured cooling command/activation pair.');
  }
  const reads = [
    [p.zoneTemperature, p.zoneTemperatureUnit],
    [p.heatingAppliedSetpoint, p.heatingAppliedSetpointUnit],
    [p.coolingAppliedSetpoint, p.coolingAppliedSetpointUnit],
    [p.heatingPower, p.heatingFeedbackExpectedUnit],
    [p.coolingPower, p.coolingFeedbackExpectedUnit],
    [p.internalHeatingRequest, p.internalHeatingRequestUnit],
    [p.internalCoolingRequest, p.internalCoolingRequestUnit],
  ].filter(([name]) => name);
  for (const [name, unit] of reads) {
    const metadata = model.measurements?.[name];
    if (!metadata) throw new Error(`This testcase has no configured output ${name}.`);
    if (!unit || metadata.Unit !== unit) throw new Error(`Configured unit for ${name} does not match BOPTEST metadata.`);
  }
  if (model.inputs[p.heatingSetpoint].Unit !== p.heatingSetpointUnit) {
    throw new Error('Configured heating setpoint unit does not match BOPTEST metadata.');
  }
  if (p.coolingSetpoint && model.inputs[p.coolingSetpoint].Unit !== p.coolingSetpointUnit) {
    throw new Error('Configured cooling setpoint unit does not match BOPTEST metadata.');
  }
  setpointBounds();
}

function clearSession() {
  cancelRun();
  model.stopRequested = false;
  model.id = null;
  model.inputs = null;
  model.measurements = null;
  model.time = null;
  model.defaultHeat = null;
  model.defaultCool = null;
  model.overrideActive = false;
  model.releaseFailure = null;
  model.uncertain = false;
  model.starting = false;
  model.cancelStart = false;
  model.phase = 'idle';
  model.targetK = null;
  blankSample();
  $('modeltime').textContent = 'MODEL TIME · —';
  $('hvac').textContent = 'HVAC · —';
  $('setpoint').value = '';
}

async function stopAllocated(id, release = false) {
  let releaseError = null;
  if (release && model.overrideActive && !model.uncertain) {
    try { await releaseOverride(id); } catch (error) {
      releaseError = error.message;
      model.releaseFailure = error.message;
    }
  }
  let stopError = null;
  try {
    await api(`/stop/${encodeURIComponent(id)}`, 'PUT', undefined, 15000);
  } catch (error) {
    stopError = error.message;
  }
  return { releaseError, stopError };
}

async function releaseOverride(id = model.id) {
  const p = POINTS;
  const body = { [p.heatingActivation]: 0 };
  if (p.coolingSetpoint) body[p.coolingActivation] = 0;
  const before = model.time;
  try {
    const sample = unwrap(await api(`/advance/${encodeURIComponent(id)}`, 'POST', body, 30000));
    const time = wireNumber(sample?.time);
    if (time === null || Math.abs(time - before - 60) > 1e-6) throw new Error('Release response did not advance exactly 60 seconds.');
    if (wireNumber(sample?.[p.heatingActivation]) !== 0
        || !near(sample?.[p.heatingAppliedSetpoint], model.defaultHeat, CASE.echoToleranceK)) {
      throw new Error('Heating release did not restore its initialized applied setpoint.');
    }
    if (p.coolingSetpoint && (wireNumber(sample?.[p.coolingActivation]) !== 0
        || !near(sample?.[p.coolingAppliedSetpoint], model.defaultCool, CASE.echoToleranceK))) {
      throw new Error('Cooling release did not restore its initialized applied setpoint.');
    }
    render(sample);
    model.overrideActive = false;
    return;
  } catch (error) {
    model.uncertain = true;
    throw error;
  }
}

function pause(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function waitUntilRunning(id) {
  const deadline = Date.now() + CASE.queueTimeoutMs;
  while (Date.now() < deadline) {
    if (model.cancelStart) return false;
    const status = unwrap(await api(`/status/${encodeURIComponent(id)}`, 'GET', undefined, 10000));
    if (model.cancelStart) return false;
    if (status === 'Running') return true;
    if (status !== 'Queued') throw new Error(`BOPTEST session entered unexpected state: ${String(status)}.`);
    setStatus('Waiting for a BOPTEST worker…');
    await pause(1000);
  }
  throw new Error('Timed out waiting for BOPTEST worker allocation.');
}

async function finishCancelledStart(id) {
  const cleanup = await stopAllocated(id, false);
  if (cleanup.stopError) {
    model.phase = 'fault';
    model.starting = false;
    setBusy(false);
    setStatus(`Stop failed after Start cancellation: ${cleanup.stopError}`, 'error');
    return;
  }
  clearSession();
  setBusy(false);
  setStatus('Stopped.');
}

async function start() {
  if (model.id || model.busy || model.uncertain) return;
  model.starting = true;
  model.cancelStart = false;
  model.phase = 'starting';
  setBusy(true);
  let acquired = null;
  let selectSent = false;
  try {
    validateConfig();
    setStatus('Connecting to BOPTEST…');
    const version = unwrap(await api('/version'));
    if (version?.version !== '0.9.0') throw new Error(`Expected BOPTEST 0.9.0; received ${version?.version || 'unknown'}.`);
    selectSent = true;
    const selected = unwrap(await api(
      `/testcases/${encodeURIComponent(CASE.testcase)}/select-async`,
      'POST',
      {},
      15000,
    ));
    acquired = selected?.testid;
    if (typeof acquired !== 'string') throw new Error('BOPTEST did not return a test ID.');
    model.id = acquired;
    model.phase = 'waiting';
    setBusy(true);
    if (model.cancelStart) {
      await finishCancelledStart(acquired);
      return;
    }
    setStatus('Waiting for a BOPTEST worker…');
    if (!await waitUntilRunning(acquired)) {
      if (!model.id) return;
      await finishCancelledStart(acquired);
      return;
    }

    if (model.cancelStart) {
      await finishCancelledStart(acquired);
      return;
    }
    model.phase = 'initializing';
    setBusy(true);
    setStatus('Initializing model…');
    const initial = unwrap(await api(
      `/initialize/${encodeURIComponent(acquired)}`,
      'PUT',
      { start_time: 0, warmup_period: 0 },
      120000,
    ));
    if (model.cancelStart) {
      await finishCancelledStart(acquired);
      return;
    }

    model.inputs = unwrap(await api(`/inputs/${encodeURIComponent(acquired)}`));
    model.measurements = unwrap(await api(`/measurements/${encodeURIComponent(acquired)}`));
    validateMetadata();
    if (model.cancelStart) {
      await finishCancelledStart(acquired);
      return;
    }

    let step = unwrap(await api(`/step/${encodeURIComponent(acquired)}`));
    if (stepValue(step) !== 60) {
      await api(`/step/${encodeURIComponent(acquired)}`, 'PUT', { step: 60 });
      step = unwrap(await api(`/step/${encodeURIComponent(acquired)}`));
      if (stepValue(step) !== 60) throw new Error(`BOPTEST step readback was ${JSON.stringify(step)}, expected 60.`);
    }
    if (model.cancelStart) {
      await finishCancelledStart(acquired);
      return;
    }

    model.defaultHeat = wireNumber(initial?.[POINTS.heatingAppliedSetpoint]);
    model.defaultCool = POINTS.coolingSetpoint ? wireNumber(initial?.[POINTS.coolingAppliedSetpoint]) : null;
    if (model.defaultHeat === null || (POINTS.coolingSetpoint && model.defaultCool === null)) {
      throw new Error('Initialization has no finite applied thermostat setpoint readback.');
    }
    const { minimum, maximum } = setpointBounds();
    if (model.defaultHeat < minimum || model.defaultHeat > maximum) {
      throw new Error('Initialized applied heating setpoint is outside the configured input bounds.');
    }
    if (POINTS.coolingSetpoint && (model.defaultCool < metadataNumber(model.inputs[POINTS.coolingSetpoint].Minimum)
        || model.defaultCool > metadataNumber(model.inputs[POINTS.coolingSetpoint].Maximum))) {
      throw new Error('Initialized applied cooling setpoint is outside the configured input bounds.');
    }
    model.targetK = model.defaultHeat;
    refreshSetpointDisplay();
    render(initial);
    model.phase = 'running';
    model.starting = false;
    setBusy(false);
    setStatus('Model ready.', 'ok');
  } catch (error) {
    blankSample();
    let cleanupError = null;
    let knownSessionStopFailed = false;
    if (acquired) {
      const cleanup = await stopAllocated(acquired, false);
      cleanupError = cleanup.stopError;
      knownSessionStopFailed = Boolean(cleanup.stopError);
    } else if (selectSent && (error.uncertain || !error.httpStatus || error.httpStatus >= 500)) {
      model.uncertain = true;
    }
    model.id = knownSessionStopFailed ? acquired : null;
    model.inputs = null;
    model.measurements = null;
    model.starting = false;
    if (knownSessionStopFailed) model.uncertain = true;
    model.phase = model.uncertain ? 'fault' : 'idle';
    setBusy(false);
    const recovery = knownSessionStopFailed
      ? ' Known session stop failed; use Stop to retry ending this session before starting again.'
      : model.uncertain && !acquired
        ? ' Selection outcome is unknown; do not retry until upstream expiry or administrative check.'
        : '';
    setStatus(`${error.message}${cleanupError ? ` · session stop failed: ${cleanupError}` : ''}${recovery}`, 'error');
  }
}

async function step() {
  if (!model.id || model.busy || model.uncertain || model.phase !== 'running') return false;
  const targetK = model.targetK;
  let limits;
  try { limits = setpointBounds(); } catch (error) { setStatus(error.message, 'error'); return; }
  if (wireNumber(targetK) === null || targetK < limits.minimum || targetK > limits.maximum) {
    setStatus(`Enter a setpoint from ${kelvinToDisplay(limits.minimum).toFixed(displayPrecision())} to ${kelvinToDisplay(limits.maximum).toFixed(displayPrecision())} °${model.displayUnit}.`, 'error');
    return;
  }

  let succeeded = false;
  const before = model.time;
  const body = { [POINTS.heatingSetpoint]: targetK, [POINTS.heatingActivation]: 1 };
  if (POINTS.coolingSetpoint) {
    body[POINTS.coolingSetpoint] = targetK + POINTS.deadbandK;
    body[POINTS.coolingActivation] = 1;
  }
  model.targetK = targetK;
  model.phase = 'advancing';
  setBusy(true);
  showSteps(true);
  try {
    let sample;
    try {
      sample = unwrap(await api(`/advance/${encodeURIComponent(model.id)}`, 'POST', body, 30000));
    } catch (error) {
      model.uncertain = true;
      blankSample();
      throw error;
    }
    const time = wireNumber(sample?.time);
    if (time === null || Math.abs(time - before - 60) > 1e-6) {
      model.uncertain = true;
      blankSample();
      throw new Error(`Advance did not confirm a 60 second model-time change (received ${String(sample?.time)}); session state is uncertain.`);
    }
    const echoOk = near(sample?.[POINTS.heatingSetpoint], body[POINTS.heatingSetpoint], CASE.echoToleranceK)
      && wireNumber(sample?.[POINTS.heatingActivation]) === 1
      && (!POINTS.coolingSetpoint
        || (near(sample?.[POINTS.coolingSetpoint], body[POINTS.coolingSetpoint], CASE.echoToleranceK)
          && wireNumber(sample?.[POINTS.coolingActivation]) === 1));
    if (!echoOk) {
      model.uncertain = true;
      blankSample();
      throw new Error('Advance did not confirm thermostat command echoes; session state is uncertain.');
    }
    try {
      render(sample);
    } catch (error) {
      model.uncertain = true;
      blankSample();
      throw error;
    }
    model.overrideActive = true;
    succeeded = true;
    setStatus('Stepped 60 simulated seconds.', 'ok');
  } catch (error) {
    setStatus(error.message, 'error');
  } finally {
    model.phase = model.uncertain ? 'fault' : 'running';
    setBusy(false);
    showSteps();
    if (model.stopRequested) { await stop(); succeeded = false; }
  }
  return succeeded;
}

async function stop() {
  cancelRun();
  if (model.busy && model.phase === 'advancing') {
    model.stopRequested = true;
    setStatus('Stopping after the current step returns…');
    return;
  }
  model.stopRequested = false;
  if (model.starting) {
    model.cancelStart = true;
    if (model.id && model.phase === 'waiting') {
      setStatus('Stop requested; removing the queued session…');
      return;
    }
    setStatus('Stop requested; waiting for Start to return so its session can be cleaned up.');
    return;
  }
  if (!model.id || model.busy) return;
  const id = model.id;
  model.phase = 'stopping';
  setBusy(true);
  const cleanup = await stopAllocated(id, true);
  if (cleanup.stopError) {
    blankSample();
    model.phase = 'fault';
    setBusy(false);
    setStatus(`Session stop failed: ${cleanup.stopError}${cleanup.releaseError ? ` · release also failed: ${cleanup.releaseError}` : ''}`, 'error');
    return;
  }
  const releaseWarning = model.releaseFailure || cleanup.releaseError;
  clearSession();
  setBusy(false);
  setStatus(releaseWarning ? `Stopped; release unverified: ${releaseWarning}` : 'Stopped.');
}

$('start').addEventListener('click', start);
$('step').addEventListener('click', step);
$('run').addEventListener('click', run);
$('stop').addEventListener('click', stop);
$('themeToggle').addEventListener('click', () => applyTheme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark'));
$('unitToggle').addEventListener('click', () => {
  model.displayUnit = model.displayUnit === 'C' ? 'F' : 'C';
  storageSet('openfdd-units', model.displayUnit === 'F' ? 'imperial' : 'si');
  updateUnitButton();
});
$('setpoint').addEventListener('input', () => {
  const entered = commandC();
  model.targetK = entered === null ? null : displayToKelvin(entered);
});

async function health() {
  try {
    const version = unwrap(await api('/version'));
    if (version?.version === '0.9.0') setStatus('BOPTEST ready. Press Start.');
    else setStatus('BOPTEST version mismatch.', 'error');
  } catch (error) {
    setStatus(`Disconnected: ${error.message}`, 'error');
  }
}

try {
  validateConfig();
  health();
} catch (error) {
  setStatus(error.message, 'error');
  $('start').disabled = true;
}
