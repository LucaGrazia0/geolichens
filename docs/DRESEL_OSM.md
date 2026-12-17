# Dresel e dati sentieristici nell’area di interesse

Scegli **Scarica con il buffer** per acquisire i sentieri alla creazione del buffer o **Scarica per un’area di interesse** per riusare i tratti scaricati per una zona. La scelta si trova in **Configurazione → Area di interesse e dati online**. [Flusso completo](AREA_INTERESSE.md#sentieri-osm).

## Diagnosi del 3 dicembre 2026

Dal computer di prova anche query minime GET/POST esterne a QGIS sono scadute dopo 35 s. La lettura dello stato e una query senza elementi sono scadute dopo 10 s. Queste prove non identificano con certezza il guasto remoto o della tratta di rete e non provano che l’utente abbia esaurito una quota. Non viene dichiarato ripristinato il servizio online.

GeoLichen distingue ora annullamento dell’utente, proprio tempo massimo e interruzione rete/QGIS (`Operation canceled`), mostrando i limiti e il tempo trascorso. Un annullamento non viene trasformato in una prova di assenza di sentieri. Si mantengono pause progressive e un solo server selezionato; non si aggirano limiti cambiando automaticamente host. Gli archivi con copertura completa possono essere usati anche durante un disservizio.

## Riferimento precedente del servizio e licenze

# Sentieri OpenStreetMap tramite Dresel

GeoLichen 15.6.39 usa Dresel Overpass per scaricare geometrie di percorsi nel buffer. La ricerca dei nomi delle località resta affidata a Photon. La rete di percorsi descrive i dati OSM attuali, non dimostra l’esistenza dei sentieri alla data di una raccolta storica e non certifica la percorribilità.

## Configurazione e copertura

In **Configurazione → Area di interesse e dati online → Servizio / regione OSM**, scegli **Dresel — Europa** per Lombardia e Italia. Sono disponibili anche Nordamerica, America centrale, Sudamerica, Asia, Africa e Oceania. I confini seguono gli estratti Geofabrik: controllali per aree di confine, specialmente la Russia. Un servizio fuori copertura può rispondere HTTP 200 con dati vuoti; GeoLichen avvisa di verificare la regione, senza interpretare il vuoto come assenza certa di sentieri. Il progetto conserva la scelta.

## Accesso e uso corretto

Il servizio è gratuito anche per uso commerciale. Il gestore chiede un contatto anticipato per impieghi su larga scala, permanenti o pesanti. Il limite dichiarato è quattro richieste contemporanee per IP/rete e regione. GeoLichen ne esegue al massimo una alla volta tramite POST identificato, con il rettangolo del buffer o dell’area di interesse più 50 m. Le linee vengono ritagliate sul contorno del poligono di partenza. Sopra circa 2.500 km² di rettangolo di richiesta, GeoLichen lo divide in quattro sottoaree scaricate in sequenza. L’unione viene salvata solo se tutte le richieste riescono. Il gestore non pubblica un limite in km². [Condizioni d’uso Dresel](https://ovp.dresel.systems/faq.html).

La cache fresca precede la rete; dopo errori sono recuperabili archivi completi fino a 30 giorni con avviso di età. Le regioni hanno spazi cache distinti. Gli archivi globali precedenti con copertura dimostrabile restano riutilizzabili, senza cambiarne la data. Una risposta parziale o di errore non diventa un dataset. Si rispettano Retry-After e pause crescenti dopo errori; 406/429 interrompono i tentativi senza cambiare host. Nessun ciclo continuo o download di interi paesi parte automaticamente. Disponibilità e tempi non sono garantiti; per uso intensivo concorda la modalità di accesso con il gestore.

## Licenze e attribuzione

Il codice originale di GeoLichen è disponibile in licenza MIT, copyright © 2026 Luca Grazia. I dati dei percorsi sono **© OpenStreetMap contributors — ODbL 1.0**. Il pannello e i metadati dei layer riportano attribuzione e collegamenti. Quando esporti o pubblichi dati conserva fonte, licenza e data; se ridistribuisci una banca dati derivata, verifica e applica gli obblighi ODbL pertinenti. Nelle mappe esportate aggiungi l’attribuzione leggibile: i metadati del layer non sostituiscono il credito nella figura.

- [Copyright OpenStreetMap e attribuzione](https://www.openstreetmap.org/copyright)
- [Licenza ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/)
- [Condizioni, copertura e limiti Dresel](https://ovp.dresel.systems/faq.html)

## Richieste e riservatezza

Overpass riceve il rettangolo geografico e i tipi di percorsi richiesti; non inviamo nomi degli esemplari, taxon, tabella dei record o chiavi personali. Il gestore dichiara di registrare, fra gli altri dati tecnici, IP, query e coordinate per 14 giorni. Puoi disattivare **Usa i sentieri OSM nell’analisi**. [Informativa del gestore](https://ovp.dresel.systems/faq.html#datenschutz).

Fonti verificate il 1 dicembre 2026. Non sono distribuiti dati OSM nello ZIP del plugin.
