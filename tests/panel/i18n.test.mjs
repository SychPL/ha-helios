// node --test tests/panel  (no npm; node >= 20)
// The editor follows Home Assistant's language: Polish stays Polish (the clock's own wording), anything else is English.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import * as I from '../../custom_components/helios/panel/helios-i18n.js';
import * as S from '../../custom_components/helios/panel/helios-schema.js';

const PANEL = new URL('../../custom_components/helios/panel/', import.meta.url);
const SOURCES = ['helios-schema.js', 'helios-panel.js'].map((name) => readFileSync(new URL(name, PANEL), 'utf8'));
const placeholders = (text) => [...text.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort();
const withLanguage = (code, fn) => { I.setLanguage(code); try { return fn(); } finally { I.setLanguage('pl'); } };

/** Every Polish source text the editor translates: t('...'), tc('ctx', '...') and the values of localized({...}). */
function sourceTexts() {
  const keys = new Set();
  for (const src of SOURCES) {
    for (const m of src.matchAll(/\bt\('((?:[^'\\]|\\.)*)'/g)) keys.add(m[1].replace(/\\'/g, "'"));
    for (const m of src.matchAll(/\btc\('(\w+)', '((?:[^'\\]|\\.)*)'/g)) keys.add(`${m[1]}|${m[2]}`);
    for (const block of src.matchAll(/localized\(\{([\s\S]*?)\}\);/g)) {
      for (const m of block[1].matchAll(/:\s*'((?:[^'\\]|\\.)*)'/g)) keys.add(m[1]);
    }
  }
  return keys;
}

test('every translated source text has an English entry with the same placeholders', () => {
  const keys = sourceTexts();
  assert.ok(keys.size > 150, `only ${keys.size} texts found - is the extraction still matching the sources?`);
  const missing = [...keys].filter((k) => !Object.hasOwn(I.CATALOGS.en, k));
  assert.deepEqual(missing, []);
  for (const k of keys) assert.deepEqual(placeholders(I.CATALOGS.en[k]), placeholders(k.replace(/^\w+\|/, '')), k);
});

test('the English catalog has no leftovers that the sources no longer use', () => {
  const keys = sourceTexts();
  assert.deepEqual(Object.keys(I.CATALOGS.en).filter((k) => !keys.has(k)), []);
});

test('no Polish text is left outside the translation helper', () => {
  for (const src of SOURCES) {
    const code = src
      .split(/\r?\n/).map((line) => line.replace(/^\s*\/\/.*$/, '').replace(/\s\/\/ .*$/, '')).join('\n') // comments
      .replace(/localized\(\{[\s\S]*?\}\);/g, 'localized({});') // translated tables
      .replace(/\btc?\((?:'\w+', )?'(?:[^'\\]|\\.)*'/g, 't(') // t('...') and tc('ctx', '...')
      .replace("replace(/[łŁ]/g, 'l')", ''); // slug(): transliteration, not text
    const left = [...code.matchAll(/[^\n]*[ąćęłńóśźżĄĆĘŁŃÓŚŹŻ][^\n]*/g)].map((m) => m[0].trim());
    assert.deepEqual(left, []);
  }
});

test('Home Assistant languages map to Polish or English', () => {
  assert.equal(withLanguage('pl', () => I.language()), 'pl');
  assert.equal(withLanguage('pl-PL', () => I.language()), 'pl');
  assert.equal(withLanguage('en-GB', () => I.language()), 'en');
  assert.equal(withLanguage('es', () => I.language()), 'en');
  assert.equal(withLanguage(undefined, () => I.language()), 'en');
  assert.equal(I.language(), 'pl'); // the default keeps the clock's wording for tests and before hass arrives
});

test('labels, actions and validation follow the language', () => {
  assert.equal(S.TYPES.climate.label, 'Termostat');
  assert.equal(withLanguage('en', () => S.TYPES.climate.label), 'Thermostat');
  assert.equal(withLanguage('en', () => S.INTENT_LABEL.activate), 'Run');
  assert.equal(withLanguage('en', () => S.LABELS.empty_card), `Card shown here when there are no alerts (YAML without id or position; types: ${S.EMPTY_TYPES.join(', ')}; empty = "No alerts")`);
  assert.equal(withLanguage('en', () => S.schemaFor('energy', S.emptyItem('energy', { column: 1, row: 1 }, []), null).find((f) => f.name === 'entity').label), 'PV power (sensor)');
  const model = { pages: [{ id: 'main', items: [{ id: 'a', type: 'tile', column: 4, row: 1, width: 2, height: 1, entity: 'light.x' }] }] };
  assert.deepEqual(S.validate(model).map((e) => e.msg), ['Element a wychodzi poza siatkę']);
  assert.deepEqual(withLanguage('en', () => S.validate(model).map((e) => e.msg)), ['Item a extends beyond the grid']);
  assert.deepEqual(withLanguage('en', () => S.validate({ pages: [] }).map((e) => e.msg)), ['Required field pages']);
});

test('new cards get English titles and type-based ids in English', () => {
  const clock = withLanguage('en', () => S.emptyItem('clock', { column: 1, row: 1 }, []));
  assert.equal(clock.id, 'clock');
  assert.equal(clock.title, 'Home');
  assert.equal(withLanguage('en', () => S.emptyItem('day_plan', { column: 1, row: 1 }, []).id), 'day-plan');
  assert.deepEqual(withLanguage('en', () => S.emptyItem('cover_group', { column: 1, row: 1 }, []).covers.map((c) => c.title)), ['Cover A', 'Cover B']);
  assert.equal(S.emptyItem('clock', { column: 1, row: 1 }, []).title, 'Dom');
  assert.equal(S.emptyItem('assistant', { column: 1, row: 1 }, []).id, 'asystent');
});

test('previews use English words and a decimal point in English', () => {
  const states = {
    'climate.living': { state: 'heat', attributes: { current_temperature: 20.46, temperature: 21.5, friendly_name: 'Living room' } },
    'lock.front': { state: 'locking', attributes: { friendly_name: 'Front door' } },
    'cover.blind': { state: 'closing', attributes: { friendly_name: 'Blind' } },
    'sensor.t': { state: '21.25', attributes: { friendly_name: 'Temp', unit_of_measurement: '°C' } },
  };
  assert.deepEqual(withLanguage('en', () => S.climatePreview({ entity: 'climate.living' }, states)), { title: 'Living room', value: '20.5°', detail: 'Target 21.5°' });
  assert.deepEqual(S.climatePreview({ entity: 'climate.living' }, states), { title: 'Living room', value: '20,5°', detail: 'Zadana 21,5°' });
  const rows = withLanguage('en', () => S.entitiesPreview({ entries: [{ entity: 'lock.front' }, { entity: 'cover.blind' }, { entity: 'sensor.t' }] }, states).rows.map((r) => r.value));
  assert.deepEqual(rows, ['Locking…', 'Closing…', '21.3 °C']);
  assert.equal(withLanguage('en', () => S.alertsPreview({ sources: [] }, states).value), '0 · No alerts');
  assert.deepEqual(withLanguage('en', () => S.predbatPreview({ entity: 'sensor.p' }, { 'sensor.p': { state: 'Demand', attributes: {} } })), { value: 'Demand', detail: 'Normal self-consumption' });
});

test('Bluetooth health is localized, including legacy clocks and an immediate packet', () => {
  const bt = { active: true, packets: 15, last_packet_seconds: 0, slots: 3, in_use: 1 };
  assert.equal(S.bluetoothSummary(null), '');
  assert.match(S.bluetoothSummary(bt), /skaner zarejestrowany/);
  assert.match(S.bluetoothSummary({ ...bt, state: 'permission' }), /lokalizacji/);
  withLanguage('en', () => {
    assert.equal(S.bluetoothSummary({ ...bt, state: 'scanning' }), 'scanning · packets: 15 · last seen 0 s ago · connections: 1/3');
    assert.equal(S.bluetoothSummary({ active: false, state: 'disabled' }), 'disabled in HA');
  });
});
