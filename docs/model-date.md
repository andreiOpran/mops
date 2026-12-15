# Modelul de date - propunere

**Stare:** propunere, de discutat și aprobat de echipă la Sprint Planning. După aprobare devine prima migrație Alembic.

![ERD](diagrams/erd.png)

Sursa diagramei: [diagrams/erd.puml](diagrams/erd.puml) (PlantUML).

## 1. Principii

### 1.1 Orarul este versionat

Fiecare versiune a orarului GTFS (o arhivă `static/*.zip` salvată de T-01) se importă separat, cu legătura `feed_version_id`. O versiune nouă nu modifică datele vechi (FR-01).

Motiv: reprocesarea arhivei în timp real (colectată din 29.10.2026) trebuie să folosească orarul valabil în ziua respectivă. La o versiune nouă, identificatorii curselor se pot schimba.

În interiorul unei versiuni, tabelele folosesc chei numerice interne (`id`), iar codul GTFS (`route_id`, `stop_id`, `trip_id`) rămâne unic per versiune. `stop_times` are ~1,45 milioane de rânduri pe versiune; cheile numerice îl păstrează compact.

### 1.2 Sosirile folosesc codurile GTFS, nu cheile interne

`arrivals` stochează `route_id`, `stop_id` și `trip_id` ca text (codurile din GTFS) și ora programată (`scheduled_at`) în fiecare înregistrare (FR-05). Astfel:

- statisticile unei linii sau stații sunt continue între versiunile orarului (linia `112` rămâne `112`);
- o înregistrare rămâne validă chiar dacă versiunea de orar se schimbă sau este ștearsă.

`feed_version_id` arată ce versiune de orar a fost folosită la calcul.

### 1.3 Orele

- În `stop_times`, orele se stochează ca secunde față de începutul zilei de serviciu (`arrival_seconds`). Orele GTFS pot depăși 24:00 (maximul în orarul actual: 25:10). Coloanele pot fi goale: GTFS permite lipsa orei la stațiile care nu sunt puncte de control (~25 000 de rânduri în orarul actual); ora programată pentru ele se interpolează la calculul întârzierii (US-03).
- `scheduled_at` se calculează conform specificației GTFS: ora 12:00 a zilei de serviciu, în Europe/Bucharest, minus 12 h, plus `arrival_seconds`. Așa se tratează corect și noaptea schimbării orei (NFR-03).
- Toate momentele se stochează ca `timestamptz`; afișarea se face în Europe/Bucharest.

### 1.4 O singură sosire pe (zi, cursă, stație)

Constrângerea unică `(service_date, trip_id, stop_sequence)` garantează criteriul de acceptare din US-02: o singură înregistrare pentru perechea (cursă, dată, stație). Reprocesarea aceleiași perioade folosește `INSERT ... ON CONFLICT` și produce aceleași sosiri.

### 1.5 Partiționare după dată

Propunerea inițială: `arrivals` partiționat lunar după `service_date` (NFR-05); amânată, vezi decizia 2 din secțiunea 5. Volum estimat din orarul actual (fără metrou): ~600 000 de opriri programate într-o zi lucrătoare, ~405 000 sâmbăta sau duminica, deci până la ~18 milioane de înregistrări pe lună (~100 MB pe zi cu indexuri). Interogările pe un interval citesc doar partițiile necesare (NFR-04).

## 2. Tabele

### 2.1 Orar GTFS (US-01)

| Tabel | Sursă GTFS | Observații |
|---|---|---|
| `feed_versions` | `feed_info.txt`, arhiva | `sha256` unic: aceeași arhivă nu se importă de două ori. `valid_from` / `valid_to` din `calendar.txt`. `retrieved_at` din numele fișierului salvat de colector (decizia 5). |
| `agencies` | `agency.txt` | STB, STV, STCM, Regio Serv, Metrorex |
| `routes` | `routes.txt` | `route_type`: 0 tramvai, 3 autobuz, 11 troleibuz, 1 metrou |
| `stops` | `stops.txt` | `parent_stop_pk` pentru stațiile cu mai multe peroane |
| `services` | `calendar.txt` | zilele în care circulă o cursă (ex. `LV` = luni-vineri) |
| `service_exceptions` | `calendar_dates.txt` | gol în versiunea actuală, păstrat pentru versiunile viitoare |
| `trips` | `trips.txt` | |
| `stop_times` | `stop_times.txt` | cheie primară `(trip_pk, stop_sequence)` |

Nu se importă: `shapes.txt` (eventual mai târziu, pentru harta din US-12), tarife, transferuri, `pathways.txt`, `levels.txt`, `translations.txt`.

### 2.2 Set de date (US-02, US-03, US-09)

**`arrivals`** (FR-05)

| Coloană | Tip | Descriere |
|---|---|---|
| `id` | bigint | identificator |
| `service_date` | date | ziua de serviciu (`start_date` din GTFS-RT) |
| `feed_version_id` | int | versiunea de orar folosită (completată la calculul întârzierii, US-03) |
| `trip_id`, `route_id`, `stop_id` | text | coduri GTFS |
| `stop_sequence` | smallint | poziția stației în cursă |
| `scheduled_at` | timestamptz | ora programată (US-03) |
| `observed_at` | timestamptz | ora reală (detectată) |
| `delay_seconds` | int | `observed_at - scheduled_at`; negativ = mai devreme (US-03) |
| `method` | enum | `stopped_at`, `sequence_advance`, `trip_update_estimate` (FR-03) |
| `vehicle_id` | text | vehiculul (opțional) |

**`departures`** (US-17): plecarea fiecărei curse din prima ei stație, cel mult una pe `(service_date, trip_id)`. Are coloanele din `arrivals`, fără `method`; `observed_at` este momentul plecării, iar `scheduled_at` ora de plecare din orar (decizia 27).

**`collection_periods`** (FR-06): perioadele în care colectarea a funcționat fără întrerupere (`started_at`, `ended_at` = prima și ultima interogare reușită), calculate din `polls/*.jsonl` ale colectorului. Timpul dintre două perioade este un gol (decizia 1).

**`processed_days`** (T-08): zilele din arhiva colectorului ale căror sosiri și întârzieri sunt deja în baza de date (`day`, `processed_at`), ca procesarea zilnică să nu le reia (decizia 25).

### 2.3 Conturi (US-14, US-15, Could)

Incluse în diagramă pentru imaginea completă; se creează doar dacă poveștile intră în Sprint.

- `users`: doar e-mailul și hash-ul parolei (NFR-06, NFR-07).
- `favorites`: `kind` = `line` sau `station`, `ref_id` = `route_id` / `stop_id`-ul unui peron al stației (decizia 24). Ștergerea contului șterge favoritele (`ON DELETE CASCADE`, GDPR).

## 3. Indexuri propuse

| Tabel | Index | Pentru |
|---|---|---|
| `routes` | `(feed_version_id, route_id)` unic, `short_name` | import, căutare linie (US-04) |
| `stops` | `(feed_version_id, stop_id)` unic, `name` (trigram, `pg_trgm`) | import, căutare stație după nume (US-04) |
| `trips` | `(feed_version_id, trip_id)` unic | potrivirea cu GTFS-RT (US-02) |
| `arrivals` | `(route_id, service_date)` și `(stop_id, service_date)`, cu celelalte coloane folosite de statistici (decizia 26) | statistici linie / stație (US-05...US-08, US-15) |
| `arrivals` | `(service_date, route_id, stop_id)`, cu `delay_seconds` (decizia 26) | clasamente (US-13) |

## 4. Trasabilitate

| Tabel | Cerințe | User Stories |
|---|---|---|
| orar GTFS | FR-01 | US-01, US-04, US-11 |
| `arrivals` | FR-03, FR-04, FR-05, NFR-03, NFR-05 | US-02, US-03, US-05...US-08, US-10, US-13 |
| `departures` | FR-04, FR-05 | US-17 |
| `collection_periods` | FR-06 | US-09 |
| `processed_days` | FR-03, FR-04 | T-08 |
| `users`, `favorites` | FR-17, FR-18, NFR-06, NFR-07 | US-14, US-15 |

## 5. Decizii

Deciziile 2, 5, 6, 7 și 8 au fost luate de PO pe 16.11.2026 (necesare pentru US-02a și US-03), de confirmat de echipă la Sprint Planning (17.11.2026). Deciziile 3 și 4 rămân deschise. Deciziile 9 și 10 (US-06), 11 și 12 (US-07), 13 și 14 (US-08), 15 și 16 (US-10) au fost luate la implementare, de confirmat de echipă.

1. **Pragul pentru goluri de date (US-09):** colectarea este întreruptă când trec mai mult de **60 s** între două interogări reușite ale fluxului Vehicle Positions (din care se detectează sosirile). Toate întreruperile scad procentul zilei, dar se listează doar golurile mai lungi de **5 minute**, conform criteriului de acceptare. Se păstrează perioadele de colectare, nu golurile: din ele se află și când a început colectarea și când s-a făcut ultima interogare. Prima zi se calculează de la miezul nopții, ultima până la ultima interogare; zilele din afara colectării apar ca necunoscute. **Decizie** luată la implementare, de confirmat de echipă.
2. **Partiționarea:** ~~lunară~~ **deloc la început.** `arrivals` este un tabel simplu cu indexuri pe `(route_id, service_date)` și `(stop_id, service_date)`; partiționarea se adaugă când volumul o cere.
3. **Zilele de sărbătoare:** orarul actual nu are `calendar_dates`, deci pentru 30.11, 1.12, 25-26.12 și 1-2.01 orarul declarat poate diferi de cel real. Propunere: marcarea acestor zile și excluderea lor din statistici (sau afișarea separată). *Deschis.*
4. **Unde rulează baza de date:** pe VPS, discul de 38 GB este folosit deja de arhiva brută (T-02). La ~100 MB pe zi, `arrivals` mai adaugă câțiva GB până la prezentarea finală. De decis împreună cu T-02. *Deschis.*
5. **Versiunea de orar valabilă într-o zi:** TPBI republică orarul modificat cu aceeași versiune și aceleași date de valabilitate (3 din 4 arhive se numesc `6.41`, toate valabile 07.10.2026 - 05.01.2027). **Decizie:** `feed_versions.retrieved_at` = momentul descărcării de către colector (din numele fișierului); o versiune se aplică de la descărcare până la următoarea.
6. **Pragul pentru pozițiile vechi (US-02a):** **120 s.** Pozițiile raportate de vehicul cu mai mult de 120 s înainte de interogare sunt ignorate.
7. **Prioritatea US-02b:** pe o oră reală, doar ~1,7% din trecerile între stații sar o stație. **Decizie:** US-02b coboară după US-08 (Should).
8. **Prima stație a unei curse (US-03):** vehiculele așteaptă la capăt și raportează `STOPPED_AT` mult înainte de plecare (pe o oră reală, mediana „întârzierii” la prima stație este de -8,5 min, până la -105 min). **Decizie:** prima stație (cel mai mic `stop_sequence` din orar) primește `feed_version_id` și `scheduled_at`, dar `delay_seconds` rămâne gol, deci nu intră în statistici. Întârzierea la plecarea din capăt se calculează separat (decizia 27, US-17).
9. **Stația din US-06:** căutarea întoarce peroane (de ex. 7 × „Piata Unirii”, deosebite prin stradă), iar stațiile părinte nu apar, pentru că nicio cursă nu oprește direct în ele. **Decizie:** statisticile unei stații sunt ale peronului ales, deci de regulă un singur sens pentru fiecare linie. Răspunde direct la întrebarea călătorului („linia mea, la stația mea”). Pentru călători, peroanele se grupează în stații (decizia 19); statisticile pe peron rămân în „Analiză”.
10. **Intervalul orar din US-06:** se filtrează după ora **programată** (ora Bucureștiului), nu după cea observată, cu începutul inclus și sfârșitul exclus; un interval ca 22:00-02:00 trece de miezul nopții. **Decizie:** un vehicul programat la 08:58 care sosește la 09:03 intră în intervalul 07:00-09:00, pentru că acesta este vehiculul pe care călătorul îl așteaptă în acel interval.
11. **Ziua săptămânii din US-07:** se ia din ziua de serviciu (`service_date`), nu din data calendaristică a orei programate, pentru că orarul are servicii pe zile (lucrătoare / weekend). O cursă din serviciul de vineri programată sâmbătă la 00:30 intră la vineri, ora 0. Ora se ia, ca în decizia 10, din ora programată (ora Bucureștiului).
12. **Ora de vârf din US-07:** ora cu cea mai mare întârziere medie dintre orele cu date, fără un număr minim de observații; la egalitate câștigă ora mai devreme. Fiecare bară arată numărul de observații, deci o oră cu puține date se poate recunoaște. **Decizie:** un prag minim (ex. 20 de observații) se adaugă doar dacă datele reale arată că este nevoie.
13. **Intervalul histogramei din US-08:** intervale de un minut, `[k min, k+1 min)`, de la -10 la +30 min; restul se adună în două intervale de capăt („< -10 min” și „≥ +30 min”), ca o singură întârziere de 45 min să nu lungească graficul. **Decizie:** limitele sunt constante în `app/routers/lines.py` și se pot schimba dacă datele reale o cer. Linia este analizată pe ambele sensuri împreună, ca în US-07.
14. **Marginea „la timp” din US-08:** intervalul +3…+4 min conține atât +180 s (la timp) cât și 181-239 s (întârziere). **Decizie:** procentele mai devreme / la timp / cu întârziere se calculează din întârzierile exacte, deci sunt corecte; în grafic sunt evidențiate doar intervalele aflate în întregime în fereastra „la timp” (-1…+3 min).
15. **Ce se exportă în US-10:** toate sosirile înregistrate care corespund filtrelor, inclusiv cele fără întârziere (încă necalculată sau prima stație a cursei), cu `scheduled_at` și `delay_seconds` goale; analistul primește înregistrarea completă și filtrează singur. Fără linie sau stație (toată rețeaua, sute de mii de rânduri pe zi), intervalul are cel mult 31 de zile. **Decizie:** fișierul are coloanele din FR-05, plus numărul liniei și numele stației (din cea mai nouă versiune de orar).
16. **Formatul CSV din US-10:** RFC 4180 (virgulă, CRLF), UTF-8 fără BOM, ca pandas și R să citească prima coloană fără caractere în plus; orele sunt ISO 8601 în ora Bucureștiului, cu fusul orar (ex. `2026-12-07T07:58:00+02:00`, NFR-03). **Decizie:** dacă echipa deschide fișierele mai ales în Excel, se poate adăuga un BOM (fără el, Excel poate afișa greșit diacriticele).
17. **Interfața pentru călător (T-05):** paginile unei linii și ale unei stații arată statisticile în cuvinte, fără tabele: un verdict din procentul de sosiri la timp (**≥ 80%** „De obicei la timp”, **60–80%** „Uneori întârzie”, **< 60%** „Des întârziat”; dacă mediana arată că vehiculele vin de obicei mai devreme, „Uneori mai devreme” / „Des mai devreme”, iar sub 60% cu mediana la mai puțin de 30 s de orar, „Imprevizibil”: cam la fel de des mai devreme ca mai târziu), „N din 10 vin la timp”, mediana ca „de obicei vine cu ~N min întârziere” și percentila 90 ca „9 din 10 vin cu cel mult N min întârziere”. Orele cu cea mai mare întârziere medie sunt primele două dintre orele cu cel puțin 5% din observațiile orei celei mai aglomerate. Intervalele orare ale stației sunt fixe: dimineața 06-10, prânz 10-16, seara 16-20, noaptea 20-06. Sub **30 de sosiri** nu se dă verdict („Prea puține date”). Verdictul unei linii pe pagina unei stații se calculează doar din sosirile din acea stație, iar pe pagina liniei din toate stațiile ei, deci pot diferi; fiecare pagină spune ce acoperă („La această stație”, „Pe toată linia”). **Decizie:** pragurile sunt în `frontend/src/friendly.ts` și se pot ajusta după datele reale. Statisticile detaliate (tabele, histogramă, export) rămân deschise tuturor, în secțiunea „Analiză” (toate categoriile de utilizatori folosesc aplicația fără cont, secțiunea 2 din cerințe).
18. **Pagina de start și harta (T-05):** pagina de start are doar titlul „Verifică ce întârziere are linia ta”, căutarea și o previzualizare a hărții care deschide harta pe tot ecranul (`#/map`). Harta arată toate stațiile deservite de autobuz, tramvai sau troleibuz din cea mai nouă versiune de orar (`GET /api/stops`, ~4 200 de puncte), pe hărți OpenStreetMap afișate cu Leaflet, cu culorile atenuate și puncte cărămizii care cresc la zoom; căutarea de pe hartă duce harta la stația aleasă și îi deschide panoul cu liniile. Interfața are o temă luminoasă și una întunecată (gri, nu negru), aleasă din bara de sus și ținută minte în browser. Conținutul este centrat, cel mult 1 200 px lățime (~62% dintr-un ecran de 1 920 px). Pagina unei linii arată traseul ei pe o hartă încadrată automat după lungimea liniei (`GET /api/lines/{id}/path`: stațiile fiecărui sens, în ordine, din cursa cu cele mai multe stații), cu stația de unde a venit utilizatorul marcată; stațiile sunt unite prin segmente drepte, pentru că forma străzilor (`shapes.txt`) nu se importă. Pe hartă și în căutare apar stații, nu peroane (decizia 19). **Decizie:** vehiculele în timp real pe hartă rămân pentru US-12.
19. **Stații din peroane (US-06b):** orarul are câte un `stop_id` pentru fiecare peron (7 × „Piata Unirii”, câte unul pe fiecare stradă), iar nu există o legătură peron–stație pentru autobuze, tramvaie și troleibuze. **Decizie:** peroanele cu același nume (fără diferențe de majuscule și diacritice) aflate la cel mult **400 m** unul de altul formează o stație, cât timp stația nu depășește **550 m** de la un capăt la altul (altfel opririle de pe o stradă lungă, ca „Calea Moșilor”, s-ar lega în lanț). Pe orarul actual: 4 163 de peroane → 1 925 de stații (ex. „Piata Unirii” 7 peroane, „Ghencea” 17); „1 Decembrie 1918” din București și din Ilfov (la ~31 km) rămân separate. Identificatorul stației este cel mai mic `stop_id` al peroanelor ei. Pagina stației arată fiecare linie pe ambele sensuri, din sosirile de la toate peroanele; statisticile pe peron rămân în „Analiză”. Limitele sunt în `backend/app/stations.py`.
20. **Conturi și sesiuni (US-14):** parolele se păstrează doar ca hash **bcrypt** (bcrypt citește cel mult 72 de octeți, deci parolele mai lungi sunt refuzate). La autentificare se deschide o **sesiune de 7 zile** (tabelul `sessions`), după care utilizatorul se autentifică din nou. Cererile folosesc un **token de acces JWT de 15 minute**, care numește sesiunea; un **token de reîmprospătare** aleator, păstrat de browser într-un cookie `httpOnly` (inaccesibil scripturilor, `SameSite=Strict`, doar pentru `/api/auth`), obține tokenuri de acces noi și se înlocuiește la fiecare folosire; în baza de date se păstrează doar hash-ul lui. **Decizie:** sesiunea se verifică la fiecare cerere, deci deconectarea și ștergerea contului au efect imediat, nu după expirarea tokenului. Ștergerea contului cere parola și șterge contul cu toate sesiunile (`ON DELETE CASCADE`), la fel și favoritele din US-15. În producție se setează `JWT_SECRET` (o valoare lungă, aleatoare) și `COOKIE_SECURE=true` (cookie doar prin HTTPS).
21. **Ora stațiilor sărite (US-02b):** pe o oră reală de vârf (10.12.2026, 07:00-08:00 UTC) au fost sărite 1 442 de stații, ~6,5% din total, mai mult decât cele ~1,7% din decizia 7. 1 433 dintre ele aveau o estimare în Trip Updates, dar ~66% din estimări erau mai târzii decât momentul în care vehiculul fusese deja văzut după stație, de obicei cu 2-4 minute. **Decizie:** o stație sărită primește ultima estimare publicată până la acel moment, limitată la intervalul dintre cele două poziții între care a fost sărită, cu metoda `trip_update_estimate`; fără estimare nu se înregistrează nicio sosire, iar o sosire din poziții nu este înlocuită niciodată. Dacă între două poziții trec mai mult de **60 s**, la fel se calculează și ora stației spre care mergea vehiculul: până acum primea ora poziției următoare, cu până la ~37 min prea târziu în ora verificată. Fără estimare rămâne `sequence_advance`, ca în US-02a. Pragul este `max_gap` în `backend/app/arrivals/detector.py`.
22. **Clasamentul din US-13:** liniile și stațiile se ordonează după întârzierea medie; la egalitate, prima este cea cu mai multe observații. O linie cuprinde ambele sensuri, iar o stație toate peroanele ei (decizia 19), cu media calculată pe sosiri, nu pe peroane. Intră în clasament doar cele cu cel puțin **100 de observații** în intervalul ales: o singură cursă de tramvai dă ~30 de sosiri, toate întârziate împreună, deci pragul de 30 din decizia 17 ar lăsa o singură cursă proastă să ajungă pe primul loc. Intervalul are cel mult 31 de zile, ca exportul întregii rețele (decizia 15). Peroanele care nu mai există în cea mai nouă versiune de orar nu intră în clasamentul stațiilor, dar sosirile lor contează pentru linie. **Decizie** luată la implementare, de confirmat de echipă; pragul este în `backend/app/routers/rankings.py` și se poate schimba la cerere cu `min_observations`.
23. **API-ul public (US-16):** același API ca al aplicației web, doar cu endpoint-urile de citire în documentație (`/api/docs`); conturile nu apar acolo. Sosirile (`GET /api/arrivals`) se citesc în pagini de cel mult 1 000, fiecare continuând după ultima sosire din pagina precedentă (`next_cursor`), nu după un număr de rânduri sărite: ultima pagină se încarcă la fel de repede ca prima, iar sosirile adăugate între timp nu mută paginile. Fiecare adresă IP poate face **120 de cereri pe minut**, numărate în memorie, pentru toate endpoint-urile la un loc; peste limită răspunsul este `429`, cu `Retry-After`. Adresele IPv6 se numără pe rețea (/64), iar verificarea de stare (`/api/health`) nu se numără. O pagină a aplicației face cel mult ~6 cereri. Utilizatorii din aceeași rețea (ex. Wi-Fi-ul facultății) au de obicei o singură adresă, deci împart limita. **Decizie** luată la implementare, de confirmat de echipă; limita se schimbă cu `RATE_LIMIT_PER_MINUTE`.
24. **Favorite (US-15):** se salvează linii și **stații**, nu peroane (decizia 19), cel mult **50** pe cont, pentru că panoul calculează statisticile tuturor deodată. Identificatorul unei stații este cel mai mic `stop_id` al peroanelor ei și se poate schimba cu un orar nou; de aceea favoritul păstrează codul cu care a fost adăugat și se citește ca stația căreia îi aparține acum acel peron. Un favorit care nu mai există în cel mai nou orar rămâne pe panou și se poate elimina. Panoul (`#/favorites`) arată ultimele 7 zile, cu aceleași cuvinte ca pagina liniei (decizia 17); o linie cuprinde ambele sensuri, o stație toate liniile și peroanele ei. Fără cont, steaua duce la autentificare. Favoritele sunt pe server, deci aceleași pe toate dispozitivele, și se șterg odată cu contul. **Decizie** luată la implementare, de confirmat de echipă.
25. **Procesarea zilnică (T-08):** un container separat caută în fiecare oră zile încheiate și neprocesate: importă orarele noi, detectează sosirile și calculează întârzierile. Arhiva are câte un folder pentru fiecare zi **UTC**, deci o zi se procesează după ora 02:00 (03:00 vara). O zi se procesează o singură dată (`processed_days`) și se reia numai dacă a eșuat. Se caută cel mult **3 zile** în urmă, ca prima rulare pe server să nu înceapă cu săptămâni de date; zilele mai vechi se procesează separat, cu `--days`. **Decizie:** dacă un orar nu poate fi importat, nu se procesează nicio zi până la rezolvare, pentru că o întârziere calculată nu se mai schimbă. Măsurat pe 11.12.2026: 384 793 de sosiri, ~7 minute, ~370 MB de memorie.
26. **Viteza statisticilor (NFR-04):** cu 46 de zile de date reale (15,6 milioane de sosiri), graficele liniei 41 se încărcau pe server în ~14 s: sosirile unei linii sunt răspândite în tot tabelul, deci 7 zile însemnau ~19 600 de pagini citite de pe disc. **Decizie:** indexurile conțin toate coloanele folosite de statistici (`INCLUDE`), deci tabelul nu mai este citit (~270 de pagini pentru aceeași interogare). Ocupă ~2,7 GB pentru cele 46 de zile, adică `arrivals` ajunge la ~135 MB pe zi. O statistică nouă care folosește altă coloană trebuie să o adauge în index; un test verifică acest lucru. După fiecare zi procesată se rulează `VACUUM`, fără de care PostgreSQL ar citi din nou tabelul pentru zilele noi. Browserul păstrează statisticile **5 minute**, iar serverul păstrează clasamentele în memorie până la procesarea următoarei zile, pentru că ele citesc toată rețeaua. **Decizie** luată la implementare, de confirmat de echipă.
27. **Plecarea din capăt (US-17):** plecările sunt într-un tabel separat, `departures`, deci sosirile și statisticile lor rămân neschimbate (decizia 8). Pe o oră reală (10.12.2026, 07:00-08:00 UTC), multe vehicule nu trimit poziții cât așteaptă la capăt sau apar cu noua cursă abia după ce au plecat. **Decizie:** vehiculul a plecat când este văzut prima dată după prima stație, dacă a fost văzut în stație cu cel mult **60 s** înainte; altfel, doar dacă este văzut mergând chiar spre a doua stație. O cursă văzută prima dată mai departe pe traseu a plecat la o oră necunoscută și nu se înregistrează: în acea oră, aceste curse ar fi avut o „întârziere” mediană de 7-17 minute. La fel, nu se înregistrează plecările de la începutul arhivei unei zile sau de după un gol de date de peste 60 s. În ora verificată rezultă 847 de plecări (~54% din cursele programate), cu mediana de +77 s și 70% la timp. Plecările văzute abia pe drum au mediana cu aproximativ un minut mai mare decât cele văzute în stație, deci întârzierea la plecare este puțin supraestimată. **Decizie** luată la implementare, de confirmat de echipă.
