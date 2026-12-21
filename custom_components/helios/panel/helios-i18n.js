// Helios editor panel translations: plain ES module, no dependencies, testable with `node --test`.
// The Polish text in helios-schema.js / helios-panel.js is the source (and the clock's own wording for validation);
// each catalog maps that text to a translation. {name} placeholders are filled from `vars`.
// Polish stays Polish, every other Home Assistant language falls back to English. Add a locale by adding a catalog.

const EN = {
  'Wygląd kafelka': 'Tile display',
  'Nazwa i stan': 'Name and state',
  'Tylko duża ikona': 'Large icon only',
  'Wykres 24 h (sensor)': '24 h trend (sensor)',
  'Nieznany sposób wyświetlania kafelka': 'Unknown tile display mode',
  'Wykres wymaga stanu encji sensor bez atrybutu': 'A trend requires a sensor state without an attribute',
  'oczekiwanie na HA': 'waiting for HA',
  'wyłączony w HA': 'disabled in HA',
  'brak obsługi BLE': 'BLE unavailable',
  'nadaj dostęp do lokalizacji na zegarze': 'grant location permission on the clock',
  'włącz lokalizację na zegarze': 'enable location on the clock',
  'włącz Bluetooth na zegarze': 'enable Bluetooth on the clock',
  'skanowanie': 'scanning',
  'łączenie': 'connecting',
  'ponawianie': 'retrying',
  'skaner zarejestrowany': 'scanner registered',
  'skaner niedostępny w HA': 'scanner unavailable in HA',
  'pakiety: {count}': 'packets: {count}',
  'ostatni {age} s temu': 'last seen {age} s ago',
  'połączenia: {used}/{slots}': 'connections: {used}/{slots}',
  'Odśwież Bluetooth': 'Refresh Bluetooth',
  // card types
  'Zegar': 'Clock',
  'Obraz (image, camera)': 'Picture (image, camera)',
  'Odświeżanie co (tylko camera, 5-3600 s, puste = 10 s)': 'Refresh interval in seconds (camera only, 5–3600, default 10)',
  ' albo ': ' or ',
  'Pole refresh musi być liczbą od 5 do 3600': 'The refresh interval must be a whole number from 5 to 3600',
  'refresh tylko dla encji camera': 'Only camera entities support refresh',
  'Pogoda': 'Weather',
  'Kafelek (dowolna encja)': 'Tile (any entity)',
  'Odczyty (1–3 encje)': 'Readings (1–3 entities)',
  'Muzyka': 'Music',
  'Asystent': 'Assistant',
  'Plan dnia': 'Agenda (day plan)',
  'Dwie rolety': 'Cover pair',
  'Termostat': 'Thermostat',
  'Energia (PV, dom, bateria)': 'Energy (PV, house, battery)',
  'Uwagi (ostrzeżenia)': 'Alerts (warnings)',
  'Encja (wersja 2-5)': 'Entity (version 2-5)',
  'Światło (wersja 2-5)': 'Light (version 2-5)',
  'Roleta (wersja 2-5)': 'Cover (version 2-5)',
  'Brama (wersja 2-5)': 'Garage (version 2-5)',
  // tap actions
  'Nic': 'Nothing',
  'Szczegóły': 'Details',
  'Przełącz': 'Toggle',
  'Włącz': 'Turn on',
  'Wyłącz': 'Turn off',
  'Panel rolety': 'Cover controls',
  'Otwórz': 'Open',
  'Zamknij': 'Close',
  'Zatrzymaj': 'Stop',
  'Uruchom': 'Run',
  'Zamknij zamek': 'Lock',
  'Otwórz zamek': 'Unlock',
  // new cards
  'Dom': 'Home',
  'Roleta A': 'Cover A',
  'Roleta B': 'Cover B',
  // document notices
  'Ten pulpit nie ma jeszcze sekcji helios - zapis ją utworzy.': 'This dashboard has no helios section yet - saving will create it.',
  'Dokument w wersji {version}. Zapis przekształci go do wersji 6 (strony). Wymaga Heliosa 0.12; starszy zegar odrzuci dokument i zachowa poprzedni układ.':
    'Document version {version}. Saving converts it to version 6 (pages). Requires Helios 0.12; an older clock will reject the document and keep its previous layout.',
  'Nieznana wersja sekcji helios ({version}) - edytuj ręcznie.': 'Unknown helios section version ({version}) - edit it by hand.',
  // validation (the clock's DashboardSpec.java wording in Polish)
  'Wymagane pole {key}': 'Required field {key}',
  'Nieprawidłowe pole {key}': 'Invalid field {key}',
  'pages: najwyżej {max} stron': 'pages: at most {max} pages',
  'Nieprawidłowy id strony: {id}': 'Invalid page id: {id}',
  'Powtórzony id strony: {id}': 'Duplicate page id: {id}',
  'items: najwyżej {max} elementów': 'items: at most {max} items',
  'Nieobsługiwany typ elementu: {type}': 'Unsupported item type: {type}',
  'Nieprawidłowy id: {id}': 'Invalid id: {id}',
  'Powtórzony id: {id}': 'Duplicate id: {id}',
  'Dozwolony jest jeden kafelek {type}': 'Only one {type} tile is allowed',
  'Pole {key} musi być liczbą od 1 do {max}': 'Field {key} must be a number from 1 to {max}',
  'Element {id} wychodzi poza siatkę': 'Item {id} extends beyond the grid',
  'Element {id} nakłada się na inny element': 'Item {id} overlaps another item',
  'Element {id} wymaga encji z domeny {domain}': 'Item {id} requires an entity from the {domain} domain',
  'Pole niedozwolone dla typu {type}: {key}': 'Field not allowed for type {type}: {key}',
  '{key} wymaga encji {domain}': '{key} requires a {domain} entity',
  '{key} wymaga encji z domeny {domain}': '{key} requires an entity from the {domain} domain',
  'Nieprawidłowy attribute': 'Invalid attribute',
  'weather: forecast_entity i forecast_when występują razem': 'weather: forecast_entity and forecast_when go together',
  '{key} musi być obiektem': '{key} must be an object',
  '{key} musi być boolean': '{key} must be a boolean',
  'Nieznane pole {where}: {key}': 'Unknown field {where}: {key}',
  'Nieznane pole tap_action': 'Unknown field tap_action',
  'cover_group wymaga dokładnie dwóch pozycji covers': 'cover_group requires exactly two covers entries',
  'covers: ta sama roleta dwa razy': 'covers: the same cover twice',
  'Nieznana ikona: {icon}': 'Unknown icon: {icon}',
  'Encja {entity} nie obsługuje akcji {intent}': 'Entity {entity} does not support action {intent}',
  'Typ {type} dopuszcza wyłącznie tap_action.action: {action}': 'Type {type} only allows tap_action.action: {action}',
  'Akcja {intent} wymaga potwierdzenia': 'Action {intent} requires confirmation',
  'Sekcja helios przekracza 64 KiB': 'The helios section exceeds 64 KiB',
  'entities wymaga od 1 do 3 pozycji entries': 'entities requires 1 to 3 entries',
  '{key}: pozycja musi być obiektem': '{key}: each entry must be an object',
  '{key}: nieprawidłowa encja {entity}': '{key}: invalid entity {entity}',
  'Nieprawidłowa encja {key}': 'Invalid entity {key}',
  'Brak danych nie może oznaczać widoczności': 'Unavailable data cannot mean visible',
  'Brak danych nie może oznaczać ostrzeżenia': 'Unavailable data cannot raise an alert',
  'Brak danych nie może oznaczać trybu prognozy': 'Unavailable data cannot select the forecast mode',
  'Kafelek alerts ma rozmiar 1x1, 1x2 albo 2x1': 'An alerts tile is 1x1, 1x2 or 2x1',
  'alerts wymaga od 1 do {max} pozycji sources': 'alerts requires 1 to {max} sources',
  'sources: powtórzony warunek {entity} = {state}': 'sources: duplicate condition {entity} = {state}',
  'done_entity wymaga encji script, input_boolean, input_button albo button': 'done_entity requires a script, input_boolean, input_button or button entity',
  'done_label wymaga done_entity': 'done_label requires done_entity',
  'sources: off_entity i done_entity wykluczają się': 'sources: off_entity and done_entity are mutually exclusive',
  'empty: pole {key} bierze się z kafelka alerts': 'empty: field {key} comes from the alerts tile',
  'empty: dozwolone typy {types}': 'empty: allowed types {types}',
  // previews
  'Encja': 'Entity',
  'Odczyty': 'Readings',
  'Otwarta': 'Open',
  'Zamknięta': 'Closed',
  'Otwieranie…': 'Opening…',
  'Zamykanie…': 'Closing…',
  'lock|Zamknięty': 'Locked',
  'lock|Otwarty': 'Unlocked',
  'lock|Zamykanie…': 'Locking…',
  'lock|Otwieranie…': 'Unlocking…',
  'lock|Zablokowany': 'Jammed',
  'Otwarte': 'Open',
  'Zamknięte': 'Closed',
  'Wykryto': 'Detected',
  'Brak': 'Clear',
  'Tak': 'Yes',
  'Nie': 'No',
  'Włączone': 'On',
  'Wyłączone': 'Off',
  'Brak połączenia': 'Disconnected',
  'Wyłączony': 'Off',
  'Zadana {target}': 'Target {target}',
  'Uwagi': 'Alerts',
  'Brak danych: {count}': 'No data: {count}',
  'Brak danych': 'No data',
  '0 · w tym miejscu: {label}': '0 · here: {label}',
  '0 · Brak uwag': '0 · No alerts',
  'Ładowanie': 'Charging',
  'Oddawanie energii': 'Exporting',
  'Pobór energii': 'Demand',
  'Wstrzymane ładowanie': 'Hold charging',
  'Wstrzymane oddawanie': 'Hold exporting',
  'Zamrożone ładowanie': 'Freeze charging',
  'Zamrożone oddawanie': 'Freeze exporting',
  'Zwykłe zużycie własne': 'Normal self-consumption',
  // form labels
  'Moc z PV (sensor)': 'PV power (sensor)',
  'Odczyty (od 1 do 3, w kolejności wyświetlania)': 'Readings (1 to 3, in display order)',
  'Nazwa (opcjonalnie, do 40 znaków)': 'Name (optional, up to 40 characters)',
  'Tytuł': 'Title',
  'Tekst w liście (encja)': 'List text (entity)',
  'Aktywne, gdy encja': 'Active when entity',
  'ma stan': 'has state',
  'Ikona': 'Icon',
  'Światła do zgaszenia (light)': 'Lights to turn off (light)',
  'Pokaż godzinę "Aktywne od"': 'Show the "Active since" time',
  'Lampka docka miga, póki trwa (tylko najważniejsze)': 'Dock light blinks while active (most important only)',
  'Przycisk "zrobione": skrypt / przełącznik / przycisk (zamiast Zgaś)': '"Done" button: script / toggle / button (instead of Turn off)',
  'Napis na przycisku (do 12 znaków, domyślnie Zrobione)': 'Button text (up to 12 characters, default Done)',
  'Ostrzeżenia': 'Alerts',
  'Karta w tym miejscu, gdy brak uwag (YAML bez id i pozycji; typy: {types}; puste = "Brak uwag")':
    'Card shown here when there are no alerts (YAML without id or position; types: {types}; empty = "No alerts")',
  'Zużycie domu (sensor)': 'House consumption (sensor)',
  'Bateria w % (opcjonalnie)': 'Battery % (optional)',
  'Kalendarz': 'Calendar',
  'Lista zadań (opcjonalnie)': 'To-do list (optional)',
  'Identyfikator': 'ID',
  'Kolumna': 'Column',
  'Wiersz': 'Row',
  'Szerokość': 'Width',
  'Wysokość': 'Height',
  'Czujnik temperatury': 'Temperature sensor',
  'Prognoza na jutro (sensor)': "Tomorrow's forecast (sensor)",
  'Tryb prognozy: encja': 'Forecast mode: entity',
  'Tryb prognozy: stan': 'Forecast mode: state',
  'Atrybut zamiast stanu': 'Attribute instead of state',
  'Dotknięcie': 'Tap',
  'Pytaj przed wykonaniem': 'Ask before running',
  'Treść pytania': 'Question text',
  'Roleta A: encja': 'Cover A: entity',
  'Roleta A: nazwa': 'Cover A: name',
  'Roleta B: encja': 'Cover B: entity',
  'Roleta B: nazwa': 'Cover B: name',
  'Widoczny, gdy encja': 'Visible when entity',
  // panel
  'Nie udało się pobrać listy zegarów: {error}': 'Could not load the clock list: {error}',
  '{name} ma teraz własny dashboard {path} - zegar przełączy się sam.': '{name} now has its own dashboard {path} - the clock will switch over by itself.',
  '{name} przełączony na {path}, ale nie udało się go wczytać - użyj Przeładuj.': '{name} switched to {path}, but it could not be loaded - use Reload.',
  'Nie udało się utworzyć własnego dashboardu: {error}': 'Could not create its own dashboard: {error}',
  'Brak pulpitu {path} w trybie storage.': 'No storage-mode dashboard {path}.',
  'Nie udało się wczytać pulpitu: {error}': 'Could not load the dashboard: {error}',
  'Nie udało się utworzyć pulpitu: {error}': 'Could not create the dashboard: {error}',
  'Dokument w wersji {version} zostanie zapisany w wersji 6. Wymaga Heliosa 0.12 - starszy zegar odrzuci go i zachowa poprzedni układ. Zapisać?':
    'The version {version} document will be saved as version 6. Requires Helios 0.12 - an older clock will reject it and keep its previous layout. Save?',
  'Nie zapisano: układ wymaga Heliosa {version}. Zaktualizuj zegary korzystające z tego pulpitu: {clocks}.':
    'Not saved: the layout requires Helios {version}. Update the clocks using this dashboard: {clocks}.',
  'wersja nieznana': 'unknown version',
  'Nie zapisano zmian. Zachowano Twój szkic. Możesz go pobrać przed przeładowaniem pulpitu.':
    'Changes were not saved. Your draft is still here. Download it before reloading the dashboard.',
  'Pobierz układ': 'Download layout',
  'Zapisano - zegar odświeży się sam.': 'Saved - the clock will refresh by itself.',
  'Odczyt różni się od zapisu. Zachowano Twój szkic.': 'The saved layout differs from your changes. Your draft is still here.',
  'Zapis nie powiódł się: {error}': 'Save failed: {error}',
  'Nazwa strony': 'Page name',
  'Kliknij dwukrotnie, aby zmienić nazwę': 'Double-click to rename',
  'Strona {n}': 'Page {n}',
  'Usunąć stronę {name} z {count} elementami?': 'Delete page {name} with {count} items?',
  'Porzucić niezapisane zmiany?': 'Discard unsaved changes?',
  'strona {n}': 'page {n}',
  'Niezapisane zmiany': 'Unsaved changes',
  'Najpierw zapisz albo przeładuj': 'Save or reload first',
  'Kopia bieżącego dokumentu tylko dla tego zegara': 'A copy of the current document for this clock only',
  'połączony': 'connected',
  'rozłączony': 'disconnected',
  ' · wspólny z: {names}': ' · shared with: {names}',
  ' · wymaga Heliosa {version}': ' · requires Helios {version}',
  'Utwórz pulpit': 'Create dashboard',
  'Własny dashboard': 'Own dashboard',
  'Przeładuj': 'Reload',
  'Zapisuję…': 'Saving…',
  'Zapisz': 'Save',
  'Zmieniono poza edytorem - Przeładuj, aby zobaczyć aktualny układ.': 'Changed outside the editor - Reload to see the current layout.',
  'Formularze HA niedostępne - używam prostych pól.': 'HA forms unavailable - using simple fields.',
  'Brak sparowanych zegarów.': 'No paired clocks.',
  '+ strona': '+ Page',
  'nazwa': 'Rename',
  'usuń stronę': 'Delete page',
  '· strona {n} z {total} (na zegarze: przesuń palcem)': '· page {n} of {total} (on the clock: swipe)',
  'Kliknij + w pustej komórce, aby dodać kartę.': 'Click + in an empty cell to add a card.',
  'Typ karty': 'Card type',
  'Zmienić typ karty? Jej ustawienia zostaną utracone.': 'Change the card type? Its settings will be lost.',
  'Dodaj kartę': 'Add card',
  'Wydarzenia i zadania na zegarze': 'Events and tasks on the clock',
  'Rozmawiaj': 'Talk',
  'warunkowy': 'conditional',
  'Karta': 'Card',
  'Kliknij kartę, aby ją edytować, albo pustą komórkę, aby dodać nową.': 'Click a card to edit it, or an empty cell to add a new one.',
  'Zamień na tile': 'Convert to tile',
  'Usuń': 'Delete',
};

export const CATALOGS = { pl: null, en: EN }; // pl: the source text itself

// Polish until the panel reports Home Assistant's language, so node tests and the clock's wording stay as they are.
let current = 'pl';

/** Picks the catalog for a Home Assistant language ("pl", "en-GB", "es"...): Polish for Polish, English otherwise. */
export function setLanguage(code) {
  const base = String(code || '').toLowerCase().split(/[-_]/)[0];
  current = Object.hasOwn(CATALOGS, base) ? base : 'en';
  return current;
}
export function language() { return current; }
/** Intl locale for number formatting in previews. */
export function locale() { return current === 'pl' ? 'pl-PL' : current; }
/** "20.5" with the decimal separator the clock uses in this language. */
export function decimal(text) { return current === 'pl' ? String(text).replace('.', ',') : String(text); }

function fill(text, vars) {
  return vars ? text.replace(/\{(\w+)\}/g, (m, k) => (Object.hasOwn(vars, k) ? String(vars[k]) : m)) : text;
}
/** Translates Polish source text; missing entries stay Polish rather than breaking the editor. */
export function t(text, vars) {
  const catalog = CATALOGS[current];
  return fill(catalog && Object.hasOwn(catalog, text) ? catalog[text] : text, vars);
}
/** Like t, for source text that needs a different translation in one context (Polish "Zamykanie…" is closing and locking). */
export function tc(context, text, vars) {
  const catalog = CATALOGS[current], key = `${context}|${text}`;
  return catalog && Object.hasOwn(catalog, key) ? fill(catalog[key], vars) : t(text, vars);
}
/** An object whose values are translated whenever they are read: {key: 'source'} or {key: () => text}. */
export function localized(map) {
  const out = {};
  for (const [key, value] of Object.entries(map)) {
    Object.defineProperty(out, key, { enumerable: true, get: typeof value === 'function' ? value : () => t(value) });
  }
  return out;
}
