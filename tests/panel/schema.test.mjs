// node --test tests/panel  (no npm; node >= 20)
// The validator must refuse exactly what the clock refuses (dash: DashboardSpecTest, DashboardSpecV6Test), with the same words.
import test from 'node:test';
import assert from 'node:assert/strict';
import * as S from '../../custom_components/helios/panel/helios-schema.js';

test('dashboard compatibility uses the newest feature on every page and every clock sharing it', () => {
  const model = { pages: [
    { id: 'main', items: [S.emptyItem('tile', { column: 1, row: 1 }, [], 'sensor.a')] },
    { id: 'today', items: [S.emptyItem('day_plan', { column: 1, row: 1 }, [])] },
  ] };
  assert.equal(S.requiredAppVersion(model), '0.21.0');
  const clocks = [
    { entry_id: 'a', name: 'A', dashboard_path: 'shared', app_version: '0.21.0' },
    { entry_id: 'b', name: 'B', dashboard_path: 'shared', app_version: '0.19.0' },
    { entry_id: 'c', name: 'C', dashboard_path: 'other', app_version: '0.12.0' },
  ];
  assert.deepEqual(S.incompatibleClocks(model, clocks, 'shared').map((c) => c.entry_id), ['b']);
  clocks[1].app_version = '0.21.1';
  assert.deepEqual(S.incompatibleClocks(model, clocks, 'shared'), []);
  clocks[0].app_version = null;
  assert.deepEqual(S.incompatibleClocks(model, clocks, 'shared').map((c) => c.entry_id), ['a']);
});

test('compatibility includes cards introduced in patch versions', () => {
  const alerts = S.emptyItem('alerts', { column: 1, row: 1 }, []);
  assert.equal(S.requiredAppVersion({ pages: [{ id: 'main', items: [alerts] }] }), '0.17.0');
  alerts.sources = [{ blink: true, done_entity: 'input_button.done' }];
  assert.equal(S.requiredAppVersion({ pages: [{ id: 'main', items: [alerts] }] }), '0.18.0');
  alerts.sources[0].blink = false;
  assert.equal(S.requiredAppVersion({ pages: [{ id: 'main', items: [alerts] }] }), '0.17.1');
});

test('day plan card keeps a calendar and optional task list through the editor', () => {
  const item = S.emptyItem('day_plan', {column:1,row:1}, []);
  assert.equal(item.width, 2); assert.equal(item.height, 2);
  item.calendar_entity = 'calendar.home'; item.todo_entity = 'todo.home';
  assert.deepEqual(S.validate({pages:[{id:'main',items:[item]}]}), []);
  assert.deepEqual(S.fromForm('day_plan', S.toForm(item)), item);
  const fields = S.schemaFor('day_plan', item).map((s) => s.name);
  assert.ok(fields.includes('calendar_entity')); assert.ok(fields.includes('todo_entity'));
  item.calendar_entity = 'sensor.wrong';
  assert.ok(S.validate({pages:[{id:'main',items:[item]}]}).some((e) => e.msg.includes('calendar')));
});

// Adapted from Mark Graham's c93a21326565d336219b4a1cfef0b044edae6fc6 and 150f11c0a3efb00fb0e5a1634d092d7b09ae318e.
test('local shortcuts accept only the fixed Spotify and Assist actions', () => {
  const spotify = S.emptyItem('spotify', {column:1,row:1}, []);
  const assistant = S.emptyItem('assistant', {column:2,row:1}, [], 'sensor.voice');
  assert.equal(assistant.title, undefined); // the clock chooses its translated default
  assert.equal(spotify.title, undefined);
  assert.deepEqual(S.validate({pages:[{id:'office',items:[spotify,assistant]}]}), []);
  spotify.package = 'other.app';
  assert.ok(S.validate({pages:[{id:'office',items:[spotify,assistant]}]}).some(e => e.msg.includes('package')));
});

test('Predbat preview uses active status detail without a future target', () => {
  const card = S.emptyItem('predbat', {column:1,row:1}, [], 'predbat.status');
  assert.equal(card.title, undefined);
  assert.deepEqual(S.validate({pages:[{id:'office',items:[card]}]}), []);
  const states = {'predbat.status': {state:'Charging',attributes:{detail:' target 23%-100%'}}};
  assert.deepEqual(S.predbatPreview(card,states),{value:'Ładowanie',detail:'23% → 100%'});
  states['predbat.status'] = {state:'Exporting',attributes:{detail:'target 80%-67%'}};
  assert.equal(S.predbatPreview(card,states).detail,'80% → 67%');
  states['predbat.status'] = {state:'Demand',attributes:{}};
  assert.equal(S.predbatPreview(card,states).detail,'Zwykłe zużycie własne');
});

const item = (id, type, column, row, width = 1, height = 1, extra = {}) => ({ id, type, column, row, width, height, ...extra });
const tile = (id, entity, column, row, extra = {}) => item(id, 'tile', column, row, 1, 1, { entity, ...extra });
function example() {
  return { pages: [
    { id: 'main', title: 'Dom', items: [
      item('clock', 'clock', 1, 1, 2, 2, { title: 'Dom' }),
      item('weather', 'weather', 3, 1, 2, 1, { entity: 'weather.forecast_dom' }),
      tile('salon', 'light.salon', 3, 2, { icon: 'mdi:ceiling-light', tap_action: { action: 'toggle' } }),
      tile('roleta', 'cover.roleta_salon', 4, 2),
      tile('temp', 'sensor.temperatura_salon', 1, 3, { title: 'Salon' }),
      tile('wilg', 'sensor.czujnik_salon', 2, 3, { attribute: 'humidity', icon: 'mdi:water-percent' }),
      tile('zamek', 'lock.drzwi', 3, 3, { tap_action: { action: 'lock' }, confirmation: { enabled: true, text: 'Zamknąć drzwi?' } }),
      item('music', 'music', 4, 3),
    ] },
    { id: 'sypialnia', title: 'Sypialnia', items: [
      item('rolety', 'cover_group', 1, 1, 1, 1, { covers: [{ entity: 'cover.a', title: 'Roleta A' }, { entity: 'cover.b', title: 'Roleta B' }] }),
      tile('noc', 'scene.noc', 2, 1, { icon: 'mdi:weather-night', title: 'Dobranoc' }),
      item('garaz', 'garage', 1, 3, 4, 1, { entity: 'cover.brama', visible_when: { entity: 'binary_sensor.wieczor', state: 'on' } }),
      item('swiatla', 'entity', 3, 1, 1, 1, { entity: 'sensor.swiatla', icon: 'lightbulb', off_entity: 'light.grupa' }),
    ] },
  ] };
}
const withItem = (id, patch) => { const m = example(); for (const p of m.pages) for (const i of p.items) if (i.id === id) Object.assign(i, patch); return m; };
const msgs = (m) => S.validate(m).map((e) => e.msg);
const rejects = (m, msg) => assert.ok(msgs(m).some((x) => x.startsWith(msg)), `expected "${msg}", got ${JSON.stringify(msgs(m))}`);

test('image: an image or camera entity at any size from 1x1 to the whole grid', () => {
  const doc = (extra, width = 1, height = 1) => ({ pages: [{ id: 'main', items: [item('kurier', 'image', 1, 1, width, height, extra)] }] });
  assert.deepEqual(msgs(doc({ entity: 'image.camera_front_person' })), []);
  assert.deepEqual(msgs(doc({ entity: 'camera.front', title: 'Front', refresh: 10, visible_when: { entity: 'binary_sensor.day', state: 'on' } }, S.COLUMNS, S.ROWS)), []);
  for (const refresh of [5, 3600]) assert.deepEqual(msgs(doc({ entity: 'camera.front', refresh })), []);
});

test('image: entity is required and only image or camera; no icon or tap', () => {
  const doc = (extra) => ({ pages: [{ id: 'main', items: [item('kurier', 'image', 1, 1, 2, 2, extra)] }] });
  for (const entity of [undefined, '', 'sensor.front', 'image.', 'imagex.front', 'camera'])
    assert.deepEqual(msgs(doc(entity === undefined ? {} : { entity })), ['Element kurier wymaga encji z domeny image albo camera'], entity);
  for (const extra of [{ icon: 'mdi:cctv' }, { tap_action: { action: 'details' } }, { attribute: 'access_token' }])
    rejects(doc({ entity: 'image.front', ...extra }), `Pole niedozwolone dla typu image: ${Object.keys(extra)[0]}`);
});

test('image: refresh is a whole number of seconds 5-3600, and only for a camera', () => {
  const doc = (entity, refresh) => ({ pages: [{ id: 'main', items: [item('kurier', 'image', 1, 1, 1, 1, { entity, refresh })] }] });
  for (const refresh of [4, 3601, 10.5, '10', null, true]) assert.deepEqual(msgs(doc('camera.front', refresh)), ['Pole refresh musi być liczbą od 5 do 3600'], String(refresh));
  assert.deepEqual(msgs(doc('image.front', 10)), ['refresh tylko dla encji camera'], 'an image entity refetches on its own new state');
  rejects({ pages: [{ id: 'main', items: [tile('t', 'camera.front', 1, 1, { refresh: 10 })] }] }, 'Pole niedozwolone dla typu tile: refresh');
});

test('image: needs Helios 0.22, starts at 2x2 and keeps its fields through the editor', () => {
  const fresh = S.emptyItem('image', { column: 1, row: 1 }, [], 'camera.front');
  assert.deepEqual(fresh, { id: 'obraz', type: 'image', column: 1, row: 1, width: 2, height: 2, entity: 'camera.front' });
  assert.equal(S.requiredAppVersion({ pages: [{ id: 'main', items: [fresh] }] }), '0.22.0');
  const wire = { ...fresh, title: 'Front', refresh: 30 };
  assert.deepEqual(S.fromForm('image', S.toForm(wire)), wire);
  assert.deepEqual(S.fromForm('image', { ...S.toForm(wire), refresh: undefined }), { ...fresh, title: 'Front' }, 'a cleared refresh means the clock default');
  const schema = S.schemaFor('image', wire, null);
  assert.deepEqual(schema.find((s) => s.name === 'entity').selector, { entity: { domain: ['image', 'camera'] } });
  assert.deepEqual(schema.find((s) => s.name === 'refresh').selector.number, { min: 5, max: 3600, mode: 'box', unit_of_measurement: 's' });
  assert.equal(schema.some((s) => s.name === 'icon'), false);
});

test('entities: displays three ordered readings from any HA entity domain', () => {
  const m = { pages: [{ id: 'main', items: [item('odczyty', 'entities', 1, 1, 1, 1, {
    entries: [{ entity: 'sensor.temperature', title: 'Temperatura' }, { entity: 'input_number.target' }, { entity: 'binary_sensor.window' }],
  })] }] };
  assert.deepEqual(S.validate(m), []);
});

test('entities: entries are required and limited to one through three readings', () => {
  const doc = (extra) => ({ pages: [{ id: 'main', items: [item('odczyty', 'entities', 1, 1, 1, 1, extra)] }] });
  for (const entries of [undefined, null, {}, [], [{ entity: 'sensor.a' }, { entity: 'sensor.b' }, { entity: 'sensor.c' }, { entity: 'sensor.d' }]]) {
    assert.deepEqual(msgs(doc(entries === undefined ? {} : { entries })), ['entities wymaga od 1 do 3 pozycji entries']);
  }
  assert.deepEqual(msgs(doc({ entries: [{ entity: 'sensor.a' }] })), []);
});

test('entities: each entry strictly validates its HA id and optional label', () => {
  const doc = (entry) => ({ pages: [{ id: 'main', items: [item('odczyty', 'entities', 1, 1, 1, 1, { entries: [entry] })] }] });
  for (const [entry, want] of [
    [null, 'entries: pozycja musi być obiektem'],
    [[], 'entries: pozycja musi być obiektem'],
    ['sensor.a', 'entries: pozycja musi być obiektem'],
    [{}, 'Wymagane pole entity'],
    [{ entity: null }, 'Nieprawidłowe pole entity'],
    [{ entity: '' }, 'Nieprawidłowe pole entity'],
    [{ entity: 'sensor.' }, 'entries: nieprawidłowa encja sensor.'],
    [{ entity: 'sensor.' + 'a'.repeat(122) }, 'Nieprawidłowe pole entity'],
    [{ entity: 'sensor.a', title: null }, 'Nieprawidłowe pole title'],
    [{ entity: 'sensor.a', title: ' ' }, 'Nieprawidłowe pole title'],
    [{ entity: 'sensor.a', title: 'x'.repeat(41) }, 'Nieprawidłowe pole title'],
    [{ entity: 'sensor.a', icon: 'mdi:eye' }, 'Nieznane pole entries: icon'],
    [{ entity: 'sensor.a', attribute: 'humidity' }, 'Nieznane pole entries: attribute'],
    [{ entity: 'sensor.a', unit: '%' }, 'Nieznane pole entries: unit'],
  ]) assert.deepEqual(msgs(doc(entry)), [want]);
  assert.deepEqual(msgs(doc({ entity: 'sensor.a', title: 'x'.repeat(40) })), []);
});

test('entities: remains read-only and cannot replace an empty alerts card', () => {
  const doc = (extra) => ({ pages: [{ id: 'main', items: [item('odczyty', 'entities', 1, 1, 1, 1, { entries: [{ entity: 'number.target' }], ...extra })] }] });
  for (const extra of [{ tap_action: { action: 'toggle' } }, { confirmation: { enabled: true } }, { entity: 'sensor.a' }]) {
    assert.ok(msgs(doc(extra)).length > 0);
  }
  assert.deepEqual(msgs(doc({ title: 'Liczby', icon: 'mdi:gauge' })), []);
  const alerts = { pages: [{ id: 'main', items: [item('uwagi', 'alerts', 1, 1, 2, 1, {
    sources: [{ title: 'A', entity: 'sensor.a', when: { entity: 'binary_sensor.a', state: 'on' } }],
    empty: { type: 'entities', entries: [{ entity: 'sensor.a' }] },
  })] }] };
  assert.deepEqual(msgs(alerts), ['empty: dozwolone typy energy, climate, weather, clock, tile']);
});

test('entities: editing and saving preserve order and malformed typed entries for validation', () => {
  const wire = item('odczyty', 'entities', 1, 1, 1, 1, { title: 'Salon', entries: [{ entity: 'sensor.c', title: 'CO₂' }, { entity: 'sensor.t' }] });
  assert.deepEqual(S.fromForm('entities', S.toForm(wire)), wire);
  assert.deepEqual(S.fromLovelace({ helios: { version: 6, pages: [{ id: 'main', items: [wire] }] } }).model, { pages: [{ id: 'main', items: [wire] }] });
  for (const entries of [null, {}, [null], [{ entity: null }], [{ entity: 'sensor.a', title: null }], [{ entity: 'sensor.a', extra: true }]]) {
    const bad = { ...wire, entries };
    assert.deepEqual(S.fromForm('entities', S.toForm(bad)), bad);
  }
  const form = S.toForm(wire);
  form.entries.reverse();
  assert.equal(wire.entries[0].entity, 'sensor.c', 'editing the form must not mutate the saved model');
  const schema = S.schemaFor('entities', wire, null).find((s) => s.name === 'entries');
  assert.equal(schema.selector.object.multiple, true);
  assert.deepEqual(schema.selector.object.fields.entity.selector, { entity: {} });
  const fresh = S.emptyItem('entities', { column: 1, row: 1 }, []);
  assert.deepEqual(fresh.entries, [{ entity: '' }]);
});

test('entities: malformed lists use an object editor until repaired instead of crashing a row picker', () => {
  for (const entries of [null, {}, [null], ['sensor.a'], [[]]]) {
    const schema = S.schemaFor('entities', { entries }, null).find((s) => s.name === 'entries');
    assert.deepEqual(schema.selector, { object: {} });
  }
  const schema = S.schemaFor('entities', { entries: [{ entity: 'sensor.a' }] }, null).find((s) => s.name === 'entries');
  assert.equal(schema.selector.object.multiple, true);
});

test('entities: preview keeps the row labels and formats numeric states with their own units', () => {
  const i = { entries: [{ entity: 'sensor.temperature', title: 'Temp.' }, { entity: 'sensor.humidity' }, { entity: 'sensor.co2' }] };
  const states = {
    'sensor.temperature': { state: '23.46', attributes: { unit_of_measurement: '°C', friendly_name: 'Salon' } },
    'sensor.humidity': { state: '51', attributes: { unit_of_measurement: '%', friendly_name: 'Wilgotność' } },
    'sensor.co2': { state: '812', attributes: { unit_of_measurement: 'ppm' } },
  };
  assert.deepEqual(S.entitiesPreview(i, states), { title: 'Odczyty', rows: [
    { title: 'Temp.', value: '23,5 °C' }, { title: 'Wilgotność', value: '51 %' }, { title: 'Co2', value: '812 ppm' },
  ] });
  assert.deepEqual(S.entitiesPreview({ title: 'Status', entries: [{ entity: 'sensor.next_visit' }, { entity: 'input_number.target' }] }, {
    'sensor.next_visit': { state: 'jutro', attributes: {} }, 'input_number.target': { state: '-2.04', attributes: {} },
  }), { title: 'Status', rows: [{ title: 'Next visit', value: 'jutro' }, { title: 'Target', value: '-2' }] });
});

test('entities: unavailable rows keep an em dash beside the remaining known values', () => {
  assert.deepEqual(S.entitiesPreview({ entries: [{ entity: 'sensor.missing' }, { entity: 'sensor.unknown' }, { entity: 'sensor.offline' }] }, {
    'sensor.unknown': { state: 'unknown', attributes: {} }, 'sensor.offline': { state: 'unavailable', attributes: { unit_of_measurement: '%' } },
  }), { title: 'Odczyty', rows: [{ title: 'Missing', value: '—' }, { title: 'Unknown', value: '—' }, { title: 'Offline', value: '—' }] });
  assert.deepEqual(S.entitiesPreview({ entries: [{ entity: 'sensor.missing' }, { entity: 'sensor.ok' }] }, {
    'sensor.ok': { state: '42.04', attributes: { unit_of_measurement: 'W' } },
  }).rows, [{ title: 'Missing', value: '—' }, { title: 'Ok', value: '42 W' }]);
  assert.doesNotThrow(() => S.entitiesPreview({ entries: [null, { entity: null }] }, {}));
});

test('entities: text readings use the clock translations for binary sensors, covers and switches', () => {
  for (const [entity, state, device_class, want] of [
    ['cover.blind', 'opening', undefined, 'Otwieranie…'],
    ['lock.front', 'jammed', undefined, 'Zablokowany'],
    ['binary_sensor.window', 'on', 'window', 'Otwarte'],
    ['binary_sensor.motion', 'off', 'motion', 'Brak'],
    ['binary_sensor.dock', 'on', undefined, 'Tak'],
    ['switch.socket', 'off', undefined, 'Wyłączone'],
    ['sensor.status', 'ready', undefined, 'ready'],
    ['sensor.status', 'toString', undefined, 'toString'],
  ]) {
    const preview = S.entitiesPreview({ entries: [{ entity }] }, { [entity]: { state, attributes: { device_class } } });
    assert.equal(preview.rows[0].value, want);
  }
});

test('entities: decimal half rounding matches the clock for positive and negative readings', () => {
  for (const [state, want] of [['1.25', '1,3'], ['-1.25', '-1,3'], ['21.45', '21,5'], ['-0.04', '-0']]) {
    assert.equal(S.entitiesPreview({ entries: [{ entity: 'sensor.n' }] }, { 'sensor.n': { state, attributes: {} } }).rows[0].value, want);
  }
});

test('the example is valid and round-trips as version 6', () => {
  assert.deepEqual(S.validate(example()), []);
  const doc = S.toHelios(example());
  assert.equal(doc.version, 6);
  assert.deepEqual(S.fromLovelace({ helios: doc }).model, example());
  assert.ok(JSON.stringify(doc).length < S.MAX_BYTES);
});
test('legacy documents load as one page and say so', () => {
  const v2 = { version: 2, grid: { columns: 4, rows: 3 }, items: [item('clock', 'clock', 1, 1, 4, 3)] };
  const parsed = S.fromLovelace({ helios: v2, views: [] });
  assert.equal(parsed.legacyVersion, 2);
  assert.deepEqual(parsed.model.pages, [{ id: 'main', items: v2.items }]);
  assert.match(parsed.notice, /wersji 2/);
  assert.equal(S.fromLovelace({}).legacyVersion, null);
  assert.deepEqual(S.fromLovelace({}).model.pages, [{ id: 'main', items: [] }]);
  assert.equal(S.fromLovelace({ helios: { version: 9 } }).model, null);
});
test('geometry and identity rules use the clock wording', () => {
  rejects(withItem('garaz', { width: 5 }), 'Element garaz wychodzi poza siatkę');
  rejects(withItem('roleta', { column: 3 }), 'Element roleta nakłada się na inny element');
  rejects(withItem('roleta', { column: 0 }), 'Pole column musi być liczbą od 1 do 4');
  rejects(withItem('roleta', { id: 'Zła nazwa' }), 'Nieprawidłowy id: Zła nazwa');
  rejects(withItem('noc', { id: 'salon' }), 'Powtórzony id: salon');
  const many = example(); for (let i = 0; i < 9; i++) many.pages[1].items.push(tile('x' + i, 'light.x', 4, 1));
  rejects(many, 'items: najwyżej 12 elementów');
  const pages = example(); for (let i = 0; i < 7; i++) pages.pages.push({ id: 'p' + i, items: [] });
  rejects(pages, 'pages: najwyżej 8 stron');
  rejects({ pages: [{ id: 'main', items: [] }, { id: 'main', items: [] }] }, 'Powtórzony id strony: main');
  rejects({ pages: [{ id: 'Zła', items: [] }] }, 'Nieprawidłowy id strony: Zła');
  const music = example(); music.pages[0].items.push(item('music2', 'music', 4, 2));
  rejects(music, 'Dozwolony jest jeden kafelek music');
  const twoPages = example(); twoPages.pages[1].items.push(item('music2', 'music', 4, 1));
  assert.deepEqual(S.validate(twoPages), []);
  rejects(withItem('temp', { title: 'x'.repeat(41) }), 'Nieprawidłowe pole title');
  assert.deepEqual(S.validate({ pages: [] }), [{ page: null, id: null, msg: 'Wymagane pole pages' }]);
});
test('entities, domains and fields per type', () => {
  rejects(withItem('weather', { entity: 'sensor.pogoda' }), 'Element weather wymaga encji z domeny weather');
  rejects(withItem('garaz', { entity: 'binary_sensor.brama' }), 'Element garaz wymaga encji z domeny cover');
  rejects(withItem('salon', { entity: 'light' }), 'Element salon wymaga encji z domeny tile');
  rejects(withItem('clock', { icon: 'information' }), 'Pole niedozwolone dla typu clock: icon');
  rejects(withItem('salon', { off_entity: 'light.x' }), 'Pole niedozwolone dla typu tile: off_entity');
  rejects(withItem('salon', { icn: 'x' }), 'Pole niedozwolone dla typu tile: icn');
  rejects(withItem('wilg', { attribute: 'Bad-Name' }), 'Nieprawidłowy attribute');
  rejects(withItem('weather', { temperature_entity: 'number.t' }), 'temperature_entity wymaga encji sensor');
  rejects(withItem('weather', { forecast_entity: 'sensor.x' }), 'weather: forecast_entity i forecast_when występują razem');
  rejects(withItem('weather', { forecast_entity: 'sensor.x', forecast_when: { entity: 'binary_sensor.x', state: 'unavailable' } }), 'Brak danych nie może oznaczać trybu prognozy');
  rejects(withItem('swiatla', { off_entity: 'switch.x' }), 'off_entity wymaga encji z domeny light');
  rejects(withItem('rolety', { covers: [{ entity: 'cover.a', title: 'A' }] }), 'cover_group wymaga dokładnie dwóch pozycji covers');
  rejects(withItem('rolety', { covers: [{ entity: 'cover.a', title: 'A' }, { entity: 'cover.a', title: 'B' }] }), 'covers: ta sama roleta dwa razy');
  rejects(withItem('rolety', { covers: [{ entity: 'light.a', title: 'A' }, { entity: 'cover.b', title: 'B' }] }), 'covers wymaga encji z domeny cover');
  rejects(withItem('garaz', { visible_when: { entity: 'binary_sensor.x', state: 'unknown' } }), 'Brak danych nie może oznaczać widoczności');
  rejects(withItem('garaz', { visible_when: { entity: 'binary_sensor.x' } }), 'Wymagane pole state');
  rejects(withItem('temp', { type: 'button' }), 'Nieobsługiwany typ elementu: button');
});
test('intents follow the domain and locks always ask', () => {
  rejects(withItem('temp', { tap_action: { action: 'toggle' } }), 'Encja sensor.temperatura_salon nie obsługuje akcji toggle');
  rejects(withItem('salon', { tap_action: { action: 'open' } }), 'Encja light.salon nie obsługuje akcji open');
  rejects(withItem('salon', { tap_action: { action: 'light.turn_on' } }), 'Encja light.salon nie obsługuje akcji light.turn_on');
  rejects(withItem('salon', { tap_action: { action: 'toggle', data: {} } }), 'Nieznane pole tap_action');
  rejects(withItem('zamek', { confirmation: { enabled: false } }), 'Akcja lock wymaga potwierdzenia');
  assert.deepEqual(S.validate(withItem('temp', { confirmation: { enabled: true } })), []); // the clock accepts it on any tile
  rejects(withItem('temp', { confirmation: { enabled: 'yes' } }), 'confirmation.enabled musi być boolean');
  assert.deepEqual(S.validate(withItem('temp', { tap_action: { action: 'none' } })), []);
  rejects(withItem('garaz', { tap_action: { action: 'open' } }), 'Typ garage dopuszcza wyłącznie tap_action.action: close');
  rejects(withItem('swiatla', { tap_action: { action: 'toggle' } }), 'Typ entity dopuszcza wyłącznie tap_action.action: lights_off');
  assert.deepEqual(S.allowedIntents('lock'), ['none', 'details', 'lock', 'unlock']);
  assert.equal(S.defaultIntent('cover'), 'controls'); assert.equal(S.defaultIntent('script'), 'activate'); assert.equal(S.defaultIntent('sensor'), 'details');
});
test('icons: mdi names or the six legacy words', () => {
  rejects(withItem('salon', { icon: 'alert' }), 'Nieznana ikona: alert');
  rejects(withItem('salon', { icon: 'mdi:Bad Name' }), 'Nieznana ikona: mdi:Bad Name');
  assert.deepEqual(S.validate(withItem('salon', { icon: 'lightbulb' })), []);
  assert.deepEqual(S.validate(withItem('music', { icon: 'music' })), []);
});
test('slug: ascii, unique, bounded', () => {
  assert.equal(S.slug('Łazienka górna'), 'lazienka-gorna');
  assert.equal(S.slug('Łazienka górna', ['lazienka-gorna']), 'lazienka-gorna-2');
  assert.equal(S.slug('Łazienka górna', ['lazienka-gorna', 'lazienka-gorna-2']), 'lazienka-gorna-3');
  assert.equal(S.slug('!!!'), 'karta');
  assert.equal(S.slug('a'.repeat(50)).length, 40);
  assert.equal(S.slug('a'.repeat(50), ['a'.repeat(40)]).length, 40);
});
test('forms fold and unfold the nested wire fields', () => {
  const zamek = example().pages[0].items[6];
  const form = S.toForm(zamek);
  assert.equal(form.action, 'lock'); assert.equal(form.confirm_enabled, true); assert.equal(form.confirm_text, 'Zamknąć drzwi?');
  assert.deepEqual(S.fromForm('tile', form), zamek);
  const roleta = example().pages[0].items[3];
  assert.equal(S.toForm(roleta).action, 'controls');
  assert.deepEqual(S.fromForm('tile', S.toForm(roleta)), roleta); // the default intent is not written back
  assert.deepEqual(S.fromForm('tile', { ...S.toForm(roleta), action: 'none' }).tap_action, { action: 'none' });
  const garaz = example().pages[1].items[2];
  assert.deepEqual(S.fromForm('garage', S.toForm(garaz)), garaz);
  const rolety = example().pages[1].items[0];
  assert.deepEqual(S.fromForm('cover_group', S.toForm(rolety)), rolety);
  const weather = item('w', 'weather', 1, 1, 2, 1, { entity: 'weather.x', forecast_entity: 'sensor.j', forecast_when: { entity: 'binary_sensor.t', state: 'on' } });
  assert.deepEqual(S.fromForm('weather', S.toForm(weather)), weather);
  assert.equal(S.fromForm('tile', { ...S.toForm(roleta), title: '   ' }).title, undefined);
  assert.ok(S.schemaFor('tile', roleta).some((s) => s.name === 'action' && s.selector.select.options.map((o) => o.value).join() === 'none,details,controls,open,close,stop'));
  assert.ok(S.schemaFor('light', garaz, 2).some((s) => s.name === 'icon' && s.selector.select));
  assert.ok(!S.schemaFor('entity', garaz, 4).some((s) => s.name === 'off_entity'));
  assert.ok(S.schemaFor('entity', garaz, 5).some((s) => s.name === 'off_entity'));
});
test('legacy tiles convert to tile with the same behaviour', () => {
  const m = example();
  assert.deepEqual(S.toTile(m.pages[1].items[2]), { id: 'garaz', type: 'tile', column: 1, row: 3, width: 4, height: 1, entity: 'cover.brama', visible_when: { entity: 'binary_sensor.wieczor', state: 'on' }, icon: 'mdi:garage-open', tap_action: { action: 'close' }, confirmation: { enabled: true } });
  assert.equal(S.toTile(m.pages[1].items[3]), null); // entity + off_entity has no tile equivalent
  const light = item('l', 'light', 1, 1, 1, 1, { entity: 'light.x', title: 'L' });
  assert.deepEqual(S.toTile(light), { id: 'l', type: 'tile', column: 1, row: 1, width: 1, height: 1, entity: 'light.x', title: 'L', icon: 'mdi:lightbulb', tap_action: { action: 'toggle' } });
  const converted = example(); converted.pages[1].items[2] = S.toTile(converted.pages[1].items[2]);
  assert.deepEqual(S.validate(converted), []);
});
test('new items and placement', () => {
  const page = example().pages[0];
  assert.equal(S.fits(page.items, { column: 4, row: 2, width: 1, height: 1 }), false);
  assert.equal(S.fits(page.items, { column: 4, row: 2, width: 1, height: 1 }, 'roleta'), true);
  assert.equal(S.fits(page.items, { column: 4, row: 3, width: 2, height: 1 }, 'music'), false);
  const clock = S.emptyItem('clock', { column: 1, row: 1 }, ['zegar']);
  assert.equal(clock.id, 'zegar-2'); assert.equal(clock.width, 2);
  const t = S.emptyItem('tile', { column: 2, row: 2 }, [], 'light.x');
  assert.deepEqual(t, { id: 'kafelek', type: 'tile', column: 2, row: 2, width: 1, height: 1, entity: 'light.x' });
  assert.ok(S.emptyItem('cover_group', { column: 1, row: 1 }, []).covers.length === 2);
});
test('size limit', () => {
  const m = example(); m.pages[0].items[4].title = 'x'.repeat(40);
  for (let n = 0; n < 6; n++) m.pages.push({ id: 'p' + n, items: Array.from({ length: 12 }, (_, i) => tile('t' + n + '-' + i, 'sensor.' + 'a'.repeat(600), (i % 4) + 1, Math.floor(i / 4) + 1, { attribute: 'a'.repeat(64), visible_when: { entity: 'binary_sensor.' + 'b'.repeat(600), state: 'x'.repeat(60) } })) });
  rejects(m, 'Sekcja helios przekracza 64 KiB');
});

test('dashboardPath: helios- plus slug, Polish letters folded, free suffix, valid Lovelace url_path (SPEC 0.16)', () => {
  const lovelace = /^[a-z0-9]+(-[a-z0-9]+)+$/;
  assert.equal(S.dashboardPath('zegar gabinet'), 'helios-zegar-gabinet');
  assert.equal(S.dashboardPath('Łazienka Żółta'), 'helios-lazienka-zolta');
  assert.equal(S.dashboardPath('Helios 0f3c1b2a'), 'helios-0f3c1b2a');
  assert.equal(S.dashboardPath('Helios'), 'helios-zegar');
  assert.equal(S.dashboardPath(''), 'helios-karta');
  assert.equal(S.dashboardPath('zegar gabinet', ['helios-zegar-gabinet', 'helios-zegar-gabinet-2']), 'helios-zegar-gabinet-3');
  for (const n of ['zegar_sypialnia', '  x  ', 'Ä'.repeat(80), '---']) { const p = S.dashboardPath(n); assert.match(p, lovelace, n); assert.ok(p.length <= 64, n); }
});

test('energy: PV, required house load, optional battery - the clock\'s rules and words (SPEC 0.17)', () => {
  const energy = (extra = {}) => ({ pages: [{ id: 'main', items: [item('energia', 'energy', 4, 3, 1, 1, { entity: 'sensor.pv_power', load_entity: 'sensor.house_load', ...extra })] }] });
  assert.deepEqual(msgs(energy()), []);
  assert.deepEqual(msgs(energy({ battery_entity: 'sensor.battery_soc' })), []);
  const noLoad = energy(); delete noLoad.pages[0].items[0].load_entity;
  assert.deepEqual(msgs(noLoad), ['Wymagane pole load_entity']);
  assert.deepEqual(msgs(energy({ load_entity: 'switch.house' })), ['load_entity wymaga encji sensor']);
  assert.deepEqual(msgs(energy({ battery_entity: 'battery.x' })), ['battery_entity wymaga encji sensor']);
  assert.deepEqual(msgs(energy({ entity: 'light.pv' })), ['Element energia wymaga encji z domeny sensor']);
  assert.deepEqual(msgs(energy({ tap_action: { action: 'toggle' } })), ['Pole niedozwolone dla typu energy: tap_action', 'Pole niedozwolone dla typu energy: tap_action']);
  // the form round-trips all three sensors and labels the PV one
  const form = S.toForm(energy({ battery_entity: 'sensor.battery_soc' }).pages[0].items[0]);
  assert.deepEqual(S.fromForm('energy', form), energy({ battery_entity: 'sensor.battery_soc' }).pages[0].items[0]);
  const schema = S.schemaFor('energy', form, null);
  assert.equal(schema.find((f) => f.name === 'entity').label, 'Moc z PV (sensor)');
  assert.ok(schema.find((f) => f.name === 'load_entity').required && !schema.find((f) => f.name === 'battery_entity').required);
});

test('energy: field shapes as DashboardSpec.string() and the preview as the clock draws it (SPEC 0.17)', () => {
  const energy = (extra = {}) => ({ pages: [{ id: 'main', items: [item('energia', 'energy', 4, 3, 1, 1, { entity: 'sensor.pv', load_entity: 'sensor.load', ...extra })] }] });
  assert.deepEqual(msgs(energy({ battery_entity: null })), ['Nieprawidłowe pole battery_entity']);
  assert.deepEqual(msgs(energy({ load_entity: null })), ['Nieprawidłowe pole load_entity']);
  assert.deepEqual(msgs(energy({ load_entity: ['sensor.load'] })), ['Nieprawidłowe pole load_entity']);
  assert.deepEqual(msgs(energy({ load_entity: '   ' })), ['Nieprawidłowe pole load_entity']);
  assert.deepEqual(msgs(energy({ load_entity: 'sensor.' + 'x'.repeat(122) })), ['Nieprawidłowe pole load_entity']);
  const st = (state, unit) => ({ state, attributes: unit ? { unit_of_measurement: unit } : {} });
  const states = { 'sensor.pv': st('1504', 'W'), 'sensor.load': st('698.4', 'W'), 'sensor.bat': st('68', '%') };
  const withBattery = { entity: 'sensor.pv', load_entity: 'sensor.load', battery_entity: 'sensor.bat' };
  assert.deepEqual(S.energyPreview(withBattery, states), { title: '1504 / 698,4 W', value: '68 %' });
  assert.deepEqual(S.energyPreview({ entity: 'sensor.pv', load_entity: 'sensor.load' }, states), { title: 'PV', value: '1504 / 698,4 W' });
  assert.deepEqual(S.energyPreview(withBattery, { ...states, 'sensor.load': st('0.7', 'kW') }).title, '1504 W / 0,7 kW');
  assert.deepEqual(S.energyPreview(withBattery, { 'sensor.pv': st('1504', 'W'), 'sensor.bat': st('unavailable', '%') }), { title: '1504 W / —', value: '—' });
});

test('climate: a climate entity only, icon optional, preview as the clock draws the tile (SPEC 0.19)', () => {
  const doc = (extra = {}) => ({ pages: [{ id: 'main', items: [item('t', 'climate', 3, 1, 1, 1, { entity: 'climate.salon', ...extra })] }] });
  assert.deepEqual(msgs(doc()), []);
  assert.deepEqual(msgs(doc({ icon: 'mdi:radiator' })), []);
  assert.deepEqual(msgs(doc({ entity: 'sensor.x' })), ['Element t wymaga encji z domeny climate']);
  assert.deepEqual(msgs(doc({ tap_action: { action: 'toggle' } })), ['Pole niedozwolone dla typu climate: tap_action', 'Pole niedozwolone dla typu climate: tap_action']);
  const st = (state, attributes) => ({ 'climate.salon': { state, attributes } });
  const i = { entity: 'climate.salon' };
  assert.deepEqual(S.climatePreview(i, st('heat', { current_temperature: 23, temperature: 20.5, friendly_name: 'Salon' })), { title: 'Salon', value: '23,0°', detail: 'Zadana 20,5°' });
  assert.deepEqual(S.climatePreview(i, st('off', { current_temperature: 22, temperature: 24 })).detail, 'Wyłączony');
  assert.deepEqual(S.climatePreview(i, st('heat', { temperature: 21 })).value, '—');
  assert.deepEqual(S.climatePreview(i, st('unavailable', {})), { title: 'climate.salon', value: '—', detail: 'Brak połączenia' });
  const f = S.toForm(doc().pages[0].items[0]);
  assert.deepEqual(S.fromForm('climate', f), doc().pages[0].items[0]);
});

test('alerts: sources, sizes and the stand-in card - the clock\'s rules and words (SPEC 0.20)', () => {
  const src = (flag, extra = {}) => ({ title: flag, entity: `sensor.${flag}`, when: { entity: `binary_sensor.${flag}_pokaz`, state: 'on' }, ...extra });
  const alerts = (extra = {}, w = 2, h = 1) => ({ pages: [{ id: 'main', items: [item('uwagi', 'alerts', 1, 1, w, h, { sources: [src('garaz'), src('swiatla', { off_entity: 'light.grupa', icon: 'mdi:lightbulb' })], ...extra })] }] });
  assert.deepEqual(msgs(alerts()), []);
  assert.deepEqual(msgs(alerts({}, 1, 1)), []);
  assert.deepEqual(msgs(alerts({}, 1, 2)), []);
  assert.deepEqual(msgs(alerts({}, 2, 2)), ['Kafelek alerts ma rozmiar 1x1, 1x2 albo 2x1']);
  assert.deepEqual(msgs(alerts({ sources: [] })), ['alerts wymaga od 1 do 12 pozycji sources']);
  assert.deepEqual(msgs(alerts({ sources: [src('a'), src('a')] })), ['sources: powtórzony warunek binary_sensor.a_pokaz = on']);
  assert.deepEqual(msgs(alerts({ sources: [src('a', { off_entity: 'switch.x' })] })), ['off_entity wymaga encji z domeny light']);
  assert.deepEqual(msgs(alerts({ sources: [src('a', { show_since: 'tak' })] })), ['show_since musi być boolean']);
  assert.deepEqual(msgs(alerts({ sources: [src('a', { kolor: 'red' })] })), ['Nieznane pole sources: kolor']);
  assert.deepEqual(msgs(alerts({ sources: [src('a', { when: { entity: 'binary_sensor.a', state: 'unavailable' } })] })), ['Brak danych nie może oznaczać ostrzeżenia']);
  const noWhen = src('a'); delete noWhen.when;
  assert.deepEqual(msgs(alerts({ sources: [noWhen] })), ['when musi być obiektem']);
  assert.deepEqual(msgs(alerts({ empty: { type: 'energy', entity: 'sensor.pv', load_entity: 'sensor.dom' } })), []);
  assert.deepEqual(msgs(alerts({ empty: { type: 'music' } })), ['empty: dozwolone typy energy, climate, weather, clock, tile']);
  assert.deepEqual(msgs(alerts({ empty: { type: 'clock', column: 3 } })), ['empty: pole column bierze się z kafelka alerts']);
  assert.deepEqual(msgs(alerts({ empty: { type: 'energy', entity: 'sensor.pv' } })), ['Wymagane pole load_entity'], 'the stand-in is checked as a card of its own');
  assert.deepEqual(msgs(alerts({ entity: 'sensor.x' })), ['Pole niedozwolone dla typu alerts: entity', 'Pole niedozwolone dla typu alerts: entity']);
  // the form edits sources flat and gives the wire shape back unchanged
  const wire = alerts({ empty: { type: 'clock' } }).pages[0].items[0];
  wire.sources[0].show_since = false;
  const back = S.fromForm('alerts', S.toForm(wire));
  assert.deepEqual(back, wire);
  // preview: the clock's three states
  const now = '2026-09-25T10:00:00+00:00', older = '2026-09-25T08:00:00+00:00';
  const i = alerts().pages[0].items[0];
  assert.equal(S.alertsPreview(i, {}).value, '- · Brak danych');
  assert.equal(S.alertsPreview(i, { 'binary_sensor.garaz_pokaz': { state: 'off' }, 'binary_sensor.swiatla_pokaz': { state: 'off' } }).value, '0 · Brak uwag');
  assert.equal(S.alertsPreview(i, { 'binary_sensor.garaz_pokaz': { state: 'on', last_changed: older }, 'binary_sensor.swiatla_pokaz': { state: 'on', last_changed: now } }).value, '2 · swiatla +1');
});

test('alerts: source fields mirror the clock exactly (types, nulls, lengths, aliases, untrimmed state)', () => {
  const one = (s) => ({ pages: [{ id: 'main', items: [item('uwagi', 'alerts', 1, 1, 2, 1, { sources: [{ title: 'A', entity: 'sensor.a', when: { entity: 'binary_sensor.a', state: 'on' }, ...s }] })] }] });
  assert.deepEqual(msgs(one({ icon: 'lightbulb' })), [], 'a legacy name is an alias on the clock');
  assert.deepEqual(msgs(one({ off_entity: null })), ['Nieprawidłowe pole off_entity']);
  assert.deepEqual(msgs(one({ off_entity: ['light.a'] })), ['Nieprawidłowe pole off_entity']);
  assert.deepEqual(msgs(one({ show_since: null })), ['show_since musi być boolean']);
  assert.deepEqual(msgs(one({ when: { entity: 'binary_sensor.a', state: 'on', extra: 1 } })), ['Nieznane pole when: extra']);
  assert.deepEqual(msgs(one({ when: { entity: 'binary_sensor.a', state: 'x'.repeat(65) } })), ['Nieprawidłowe pole state']);
  const f = S.toForm(one({ when: { entity: 'binary_sensor.a', state: ' on ' } }).pages[0].items[0]);
  assert.equal(S.fromForm('alerts', f).sources[0].when.state, ' on ');
  const i = one({}).pages[0].items[0]; i.sources.push({ title: 'B', entity: 'sensor.b', when: { entity: 'binary_sensor.b', state: 'on' } });
  assert.equal(S.alertsPreview(i, { 'binary_sensor.a': { state: 'on' } }).value, '1 · A · Brak danych: 1');
});

test('alerts: broken input stays visible to validation and never breaks the form', () => {
  const card = (extra) => item('uwagi', 'alerts', 1, 1, 2, 1, { sources: [{ title: 'A', entity: 'sensor.a', when: { entity: 'binary_sensor.a', state: 'on' } }], ...extra });
  assert.doesNotThrow(() => S.toForm(card({ sources: {} })));
  assert.doesNotThrow(() => S.toForm(card({ sources: [null] })));
  const f = S.toForm(card({})); f.empty_card = 'oops';
  const back = S.fromForm('alerts', f);
  assert.equal(back.empty, 'oops');
  assert.deepEqual(msgs({ pages: [{ id: 'main', items: [back] }] }), ['empty musi być obiektem']);
  const typed = S.fromForm('alerts', { ...S.toForm(card({})), sources: [null] });
  assert.deepEqual(typed.sources, [null]);
  assert.deepEqual(msgs({ pages: [{ id: 'main', items: [typed] }] }), ['sources: pozycja musi być obiektem']);
});

test('an object field present as null is refused, as on the clock (also inside a stand-in card)', () => {
  const m = { pages: [{ id: 'main', items: [tile('t', 'light.a', 1, 1, { tap_action: null })] }] };
  assert.deepEqual(msgs(m), ['tap_action musi być obiektem']);
  const a = { pages: [{ id: 'main', items: [item('uwagi', 'alerts', 1, 1, 2, 1, { sources: [{ title: 'A', entity: 'sensor.a', when: { entity: 'binary_sensor.a', state: 'on' } }], empty: { type: 'tile', entity: 'sensor.a', tap_action: null } })] }] };
  assert.deepEqual(msgs(a), ['tap_action musi być obiektem']);
});

test('wrong types in object fields, a null title and unknown confirmation keys are refused like on the clock', () => {
  const one = (extra) => msgs({ pages: [{ id: 'main', items: [tile('t', 'light.a', 1, 1, extra)] }] });
  assert.deepEqual(one({ tap_action: false }), ['tap_action musi być obiektem']);
  assert.deepEqual(one({ title: null }), ['Nieprawidłowe pole title']);
  assert.deepEqual(one({ confirmation: { enabled: true, unexpected: 1 } }), ['Nieznane pole confirmation: unexpected']);
});

test('alerts: a "done" button per source mirrors the clock (SPEC 0.20 pkt 4a)', () => {
  const one = (s) => msgs({ pages: [{ id: 'main', items: [item('uwagi', 'alerts', 1, 1, 2, 1, { sources: [{ title: 'Śmieci jutro', entity: 'sensor.s', when: { entity: 'binary_sensor.s', state: 'on' }, ...s }] })] }] });
  assert.deepEqual(one({ done_entity: 'script.helios_smieci_wyniesione', done_label: 'Wyniesione' }), []);
  assert.deepEqual(one({ done_entity: 'input_button.x' }), []);
  assert.deepEqual(one({ done_entity: 'light.a' }), ['done_entity wymaga encji script, input_boolean, input_button albo button']);
  assert.deepEqual(one({ done_label: 'Gotowe' }), ['done_label wymaga done_entity']);
  assert.deepEqual(one({ done_entity: 'script.a', done_label: 'Bardzo dluga nazwa' }), ['Nieprawidłowe pole done_label']);
  assert.deepEqual(one({ done_entity: 'script.a', off_entity: 'light.a' }), ['sources: off_entity i done_entity wykluczają się']);
  const wire = item('uwagi', 'alerts', 1, 1, 2, 1, { sources: [{ title: 'Śmieci jutro', entity: 'sensor.s', when: { entity: 'binary_sensor.s', state: 'on' }, done_entity: 'script.w', done_label: 'Wyniesione' }] });
  assert.deepEqual(S.fromForm('alerts', S.toForm(wire)), wire);
});

test('alerts: blink per source mirrors the clock (SPEC 0.20 pkt 4b)', () => {
  const one = (s) => msgs({ pages: [{ id: 'main', items: [item('uwagi', 'alerts', 1, 1, 2, 1, { sources: [{ title: 'Garaż', entity: 'sensor.g', when: { entity: 'binary_sensor.g', state: 'on' }, ...s }] })] }] });
  assert.deepEqual(one({ blink: true }), []);
  assert.deepEqual(one({ blink: 'tak' }), ['blink musi być boolean']);
  const wire = item('uwagi', 'alerts', 1, 1, 2, 1, { sources: [{ title: 'Garaż', entity: 'sensor.g', when: { entity: 'binary_sensor.g', state: 'on' }, blink: true }, { title: 'B', entity: 'sensor.b', when: { entity: 'binary_sensor.b', state: 'on' } }] });
  assert.deepEqual(S.fromForm('alerts', S.toForm(wire)), wire, 'blink kept when on, not added when off');
});

test('large icon and history preserve tile actions and require compatible displays', () => {
  const tile = S.emptyItem('tile', { column: 1, row: 1 }, [], 'light.test');
  const model = { pages: [{ id: 'main', items: [tile] }] };
  const old = S.requiredAppVersion(model);
  const normal = S.fromForm('tile', S.toForm(tile));
  assert.equal('display' in normal, false);
  tile.display = 'icon';
  assert.equal(S.requiredAppVersion(model), '0.24.0');
  assert.equal(S.fromForm('tile', S.toForm(tile)).display, 'icon');
  assert.deepEqual(S.validate(model), []);
  tile.display = 'trend';
  assert.ok(S.validate(model).some(e => e.msg.includes('sensor')));
  tile.entity = 'sensor.test';
  assert.deepEqual(S.validate(model), []);
  tile.attribute = 'foo';
  assert.ok(S.validate(model).length);
  delete tile.attribute;
  tile.display = null;
  assert.ok(S.validate(model).length);
  delete tile.display;
  assert.equal(S.requiredAppVersion(model), old);
  assert.equal(S.requiredAppVersion({ pages: [{ items: [{ type: 'alerts', empty: { type: 'tile', display: 'icon' } }] }] }), '0.24.0');
});
