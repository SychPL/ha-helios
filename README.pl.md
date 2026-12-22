# Helios - integracja Home Assistant dla Lenovo Smart Clock 2

Integracja dla zegara z aplikacją [Helios](https://github.com/SychPL/helios) (Lenovo Smart Clock 2 jako dashboard i satelita głosowy Home Assistant). Zegar łączy się z HA własnym gniazdem WebSocket; ta integracja rejestruje urządzenie i encje po stronie HA. Bez zależności pip, wyłącznie push (`iot_class: local_push`).

## Zgodność wersji

Zaktualizuj integrację w HACS do 0.25.x i zrestartuj HA. Następnie zainstaluj
[Heliosa 0.25.x](https://github.com/SychPL/helios/releases/tag/v0.25.0)
na dotychczasowej aplikacji. Zegar zachowa parowanie. Numery poprawek mogą się
różnić. Edytor pokazuje wersję każdego sparowanego zegara i minimalną wersję
wymaganą przez karty na pulpicie. Nie zapisze układu, jeżeli zegar korzystający
z tego pulpitu ma za starą lub nieznaną wersję. Najpierw zaktualizuj zegary
albo przydziel nowszemu własny pulpit. Starsze karty działają także na
starszych aplikacjach; edytor sprawdza faktyczne karty. Protokół urządzenia ma
oddzielny numer wersji.

## Co daje

| Encja | Źródło |
| --- | --- |
| `sensor` Wersja aplikacji (diagnostyczny) | wersja APK Heliosa |
| `sensor` Stan głosu | idle / listening / processing / responding / error |
| `sensor` Wersja docka (diagnostyczny) | firmware docka ładującego |
| `binary_sensor` Dock podłączony | listener OEM docka |
| `binary_sensor` Ładowanie telefonu | listener ładowania Qi; niedostępny bez docka |
| `binary_sensor` Mikrofon wyłączony przełącznikiem | włączony = przełącznik na obudowie wycisza mikrofon (od 0.25) |
| `event` Stuknięcie w obudowę | stuknięcia w zegar jako naciśnięcia przycisku, jedno lub kilka z rzędu (od 0.25) |
| `light` Lampka docka | on/off z odczytu OEM, jasność 1-10 jako nastawa |
| `number` Głośność urządzenia | `STREAM_MUSIC` 0-100 %, odczyt co 3 s |
| `media_player` Głośnik zegara | głośność, sterowanie i odtwarzanie bezpośrednio z HA od wersji 0.24 |
| `sensor` Stan Bluetooth | stan skanera BLE na zegarze |

Urządzenie w rejestrze HA ma stały identyfikator instalacji Heliosa, więc obszar przypisany w HA daje kontekst pokoju dla poleceń głosowych (`device_id` w `assist_pipeline/run`).

## Instalacja

1. HACS → Integracje → menu ⋮ → **Niestandardowe repozytoria** → dodaj URL tego repozytorium, kategoria *Integracja*.
2. Zainstaluj **Helios** i zrestartuj Home Assistant.
3. Na zegarze (Helios 0.9.0 lub nowszy): przytrzymaj HELIOS → **Paruj z HA** → wybierz swój Home Assistant z listy (mDNS) albo wpisz adres.
4. Ustawienia → Urządzenia i usługi → **Dodaj integrację** → Helios. HA pokaże 6-cyfrowy kod ważny 5 minut; zostaw to okno otwarte.
5. Na zegarze dotknij **Dalej** i wpisz kod → OK. Zegar dostaje własny token HA (bez wklejania czegokolwiek), a jeśli w HA jest integracja Music Assistant, także dostęp do muzyki.
6. Przypisz urządzenie do obszaru.

Ponowne parowanie tego samego zegara odświeża istniejący wpis (nowy token, stary unieważniony). Usunięcie integracji usuwa użytkownika HA zegara i jego token Music Assistant; zegar przestaje przekazywać `device_id` i prosi o ponowne parowanie. Zegary z Heliosem 0.8.x (parowane przez WebSocket z tokenem administratora) działają dalej do czasu ponownego parowania kodem po aktualizacji aplikacji.

## Zachowanie i bezpieczeństwo

- Encje są niedostępne, dopóki zegar nie prześle pierwszego snapshotu; rozłączenie gniazda oznacza je jako `unavailable` bez dodatkowych heartbeatów.
- [Protokół](docs/PROTOCOL.md) określa dozwolone polecenia i limity czasu. HA nie ponawia ich automatycznie.
- Każdy zegar ma własnego użytkownika systemowego HA (bez uprawnień administratora, tylko z sieci lokalnej) i token ważny 10 lat, tworzone przy parowaniu i usuwane razem z wpisem. Kanał przyjmuje tylko połączenia tego użytkownika.
- Parowanie idzie przez nieuwierzytelniony `POST /api/helios/pair` w sieci lokalnej: kod 6 cyfr ważny 5 minut, po 5 błędnych próbach z jednego adresu ten adres jest blokowany na 5 minut, odpowiedzi błędów nie zdradzają niczego, kod i token nie trafiają do dziennika.
- Music Assistant: integracja bierze adres i token z wpisu core `music_assistant`, tworzy dla zegara osobny token MA (widoczny na liście tokenów w MA) i podaje adres Sendspin (`ws://<host MA>:8927/sendspin`, do nadpisania w opcjach). Jeśli dodatek MA nie pozwala utworzyć tokenu, można wpisać własny token MA w opcjach Heliosa. Zmiana trafia do połączonego zegara bez ponownego parowania.

## Pokaz zdjęć

Zegar z Heliosem 0.25 może przy świetle pokazywać za zegarem nocnym Twoje
zdjęcia. Po ciemku ekran zostaje czarny.

1. Wgraj zdjęcia do folderu w **Media > Moje media** albo użyj albumu dowolnej
   integracji ze zdjęciami widocznej w **Mediach**, na przykład Immich.
2. Otwórz Ustawienia → Urządzenia i usługi → Helios → wybrany zegar → **Konfiguruj**.
3. Ustaw **Zegar nocny** na *Po każdej chwili ciszy*, włącz **Pokaz zdjęć przy
   świetle** i wybierz **Album ze zdjęciami**. Możesz też wpisać identyfikator.

**Zegar pokaże wszystko, co jest w tym albumie i jego podfolderach**, w losowej
kolejności, do 5000 zdjęć z 500 folderów. Wybierz album, który może stać na
widoku w tym pokoju.

Przy zapisie integracja pobiera jedno zdjęcie na próbę, więc pustego albo
nieczytelnego albumu nie przyjmie. Działają pliki JPEG, PNG, WebP i AVIF. Pliki
HEIC w zwykłym folderze są pomijane, bo Home Assistant nie umie ich otworzyć.
Zdjęcie wypełnia ekran, chyba że kadr zabrałby ponad jedną trzecią obrazu. Wtedy
widać je w całości na rozmytym tle. Nowe zdjęcia dołączą w ciągu pół godziny.

## Stuknięcie w obudowę

Lekkie stuknięcie palcem w zegar z Heliosem 0.25 trafia do encji zdarzenia
**Stuknięcie w obudowę**. To przycisk, który zgłasza `single_press` albo
`multi_press` z liczbą stuknięć w `press_count`. Dwa stuknięcia gaszą światło
w pokoju:

```yaml
triggers:
  - trigger: button.pressed   # Home Assistant 2026.12 lub nowszy
    target:
      entity_id: event.zegar_sypialnia_stukniecie_w_obudowe
    options:
      press_count: 2          # pomiń dla pojedynczego
actions:
  - action: light.turn_off
    target:
      area_id: sypialnia
```

W starszym Home Assistant użyj wyzwalacza `event.received` z `event_type:
multi_press` w `options`.

Zegar liczy stuknięcia, gdy Helios jest na ekranie, a tryb dziecięcy jest
wyłączony. Czuje ruch, a nie kliknięcie, więc nie otwieraj nim drzwi ani bramy.
O pojedynczym wiadomo pół sekundy później, gdy nie nadeszło drugie. Pojedyncze
działa też na samym zegarze: wycisza migającą lampkę i baner, a po ciemku zamienia
zegar nocny w nocne światło i z powrotem. Dwa i więcej są dla Twoich automatyzacji.

## Dźwięk z Home Assistant

W przeglądarce multimediów lub Radio Browser wybierz **Głośnik zegara**.
Music Assistant jest opcjonalny. Aby odtworzyć plik w automatyzacji, umieść
go w lokalnym katalogu multimediów HA i podstaw identyfikator swojego głośnika.

```yaml
action: media_player.play_media
target:
  entity_id: media_player.studio_clock_speaker
data:
  media_content_id: media-source://media_source/local/chime.mp3
  media_content_type: music
```

W `media_content_id` możesz też podać bezpośredni adres HTTP(S) dźwięku
obsługiwanego przez Androida 10. Adres musi być dostępny z sieci zegara.
Ładowanie trwa najwyżej 12 s i można je zatrzymać. Gdy pojawi się
`speaker_busy`, zatrzymaj odtwarzanie w Music Assistant, aby zwolnić głośnik.
Adres odtwarzanego pliku nie trafia do stanu encji.

## Proxy Bluetooth

Integracja Bluetooth w HA może odbierać z zegara rozgłoszenia BLE i korzystać
z trzech połączeń GATT. Proxy jest domyślnie włączone dla obsługiwanych
zegarów. Aby zatrzymać przesyłanie identyfikatorów i rozgłoszeń pobliskich
urządzeń do HA, wyłącz **Proxy Bluetooth** w opcjach danego zegara.

Android 10 wymaga włączonego Bluetooth, lokalizacji i zgody na dostęp do
lokalizacji. Helios nie odczytuje współrzędnych GPS. Stan i brakujące zgody
widać w menu zegara. Panel HA pokazuje też liczbę pakietów, czas od ostatniego
i zajęte sloty. Proxy nie obsługuje Bluetooth Classic ani parowania z urządzeniami.

## Rozwój

`pip install -r requirements_test.txt && python -m pytest tests` (Python 3.14, instaluje Home Assistant 2026.8.3 przez `pytest-homeassistant-custom-component`) uruchamia testy czystych helperów i testy komponentowe parowania, tożsamości i kanału. Workflow GitHub uruchamia hassfest, walidację HACS, te testy i kontrolę importu.

Protokół kanału (`helios/connect`, `helios/state`, `helios/event`, `helios/result`) opisuje specyfikacja w repozytorium aplikacji: `docs/SPEC-0.7-home-assistant-integration.md`.

## Edytor dashboardu

Panel używa języka polskiego lub angielskiego według ustawień HA. Kliknij
dwukrotnie nazwę strony, aby ją zmienić. Typ karty zmienisz w formularzu.
Gdy ktoś zapisze nowszy układ, użyj **Pobierz układ**, aby zachować swoją
wersję przed odświeżeniem.

[Przykładowy pulpit](https://github.com/SychPL/helios/blob/v0.24.0/ha/helios-clock-024.yaml)
pokazuje samą ikonę (`display: icon`) i wykres za 24 zakończone godziny
(`display: trend`). Wykres wymaga liczbowej encji `sensor.*` bez atrybutu
i statystyk rejestratora. Luki w historii nie ukrywają aktualnego odczytu.
Od 0.24 dotknięcie karty obrazu z encją `camera.*` otwiera podgląd MJPEG
przez HA na maksymalnie minutę. Dotknij ponownie, aby go zamknąć.

Karty **Spotify** (`spotify`), **Asystent** (`assistant`) i **Predbat** (`predbat`)
pojawiły się w edytorze 0.21 i wymagają Heliosa 0.20 na zegarze. Spotify otwiera
lokalną aplikację; Asystent uruchamia istniejącą rozmowę Assist i może pokazać
stan czujnika głosu zegara; Predbat pokazuje tylko bieżący stan encji `predbat.*`
oraz jej atrybut `detail`, bez wysyłania poleceń. Autor zmian źródłowych jest
wskazany w [NOTICE](NOTICE).

Karta **Plan dnia** (`day_plan`) wybiera jeden kalendarz i opcjonalną listę
zadań. Pokazuje najbliższe pozostałe dziś wydarzenie i najwyżej dwa otwarte
zadania; odświeża się co pięć minut i niczego nie zapisuje w HA. Wymaga
Heliosa 0.21 na zegarze i edytora 0.21.

Karta **Odczyty (1–3 encje)** (`entities`) pokazuje od jednego do trzech wierszy w podanej kolejności. Wybierz encje na liście karty i opcjonalnie nadaj im krótkie nazwy. Dopuszcza dowolną domenę HA; wartości liczbowe mają najwyżej jedno miejsce po przecinku i jednostkę z encji, a brak encji, `unknown` lub `unavailable` daje `—` w danym wierszu. Karta służy do wyświetlania wartości. Domyślny tytuł to `Odczyty`, a ikona nagłówka `mdi:format-list-bulleted`. Przed zapisaniem karty zaktualizuj zegar do Heliosa 0.19 lub nowszego; starszy zegar odrzuci dokument i zachowa poprzedni układ. Schemat pulpitu pozostaje w wersji 6.

Pozycja **Helios** w pasku bocznym (tylko administrator) to wizualny edytor układu zegara: siatka 4×3, strony, formularz na kartę. Kliknij pustą komórkę, aby dodać kartę; kliknij kartę, aby ją edytować lub usunąć. Wybór encji i ikon to formularze HA (`ha-form`); gdy się nie załadują, panel przechodzi na zwykłe pola z listą encji. Edytor sprawdza układ regułami i słowami zegara - to, co przyjmie, przyjmie też zegar.

Edytuje sekcję `helios` pulpitu w trybie storage (domyślnie `helios-clock`, inny z listy) poleceniami frontendu `lovelace/config` i `lovelace/config/save`; reszta pulpitu zostaje nietknięta. Przed zapisem czyta pulpit ponownie i odmawia nadpisania wersji zmienionej w międzyczasie. Dokument w schemacie 2-5 wczytuje się jako jedna strona i przy pierwszym zapisie przechodzi na schemat 6 - wymaga to Heliosa 0.12; starszy zegar odrzuci dokument i zachowa poprzedni układ. JavaScript jest publiczny (bez sekretów); jedyną drogą zapisu jest `lovelace/config/save`, które HA udostępnia tylko administratorom.

## Wygląd zegara (tło i motyw)

Ustawienia → Urządzenia i usługi → Helios → wybrany zegar → **Konfiguruj**:

- motyw: Ciepły grafit / Nocny błękit,
- tło: kolor motywu, zachowaj bieżące zdjęcie albo wgraj nowe (JPEG/PNG do 10 MB),
- przyciemnienie 35-80 % i punkt kadru,
- adres Sendspin (puste = wyliczony z adresu Music Assistant) i adres diagnostyki (puste = brak) - zegar dostaje je od razu przez subskrypcję.

Zdjęcie jest normalizowane w HA (orientacja EXIF, usunięcie metadanych, spłaszczenie przezroczystości, obwiednia 1600×960, JPEG ≤ 2 MB) i zapisane prywatnie w `config/helios/<entry_id>/`. Zegar pobiera je uwierzytelnionym GET `/api/helios/appearance/<entry_id>/<image_id>` (tylko właściciel parowania albo administrator). Zapis wyglądu nie restartuje integracji, muzyki ani zegara - zegar dostaje pełny snapshot `appearance` przez istniejącą subskrypcję.
