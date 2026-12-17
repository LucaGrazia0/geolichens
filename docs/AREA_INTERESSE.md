# Prepara prima l’area di interesse

Puoi preparare le carte di un’area disegnata sulla mappa o ricavata da un layer poligonale. Il buffer del singolo record delimita la ricerca del punto e determina le tessere DEM da usare. Per i sentieri OSM puoi scegliere di lavorare sul buffer oppure sull’area di interesse.

## Passaggi

1. Apri **Configurazione → Area di interesse e dati online**.
2. Premi **Definisci area di interesse…** e disegna un rettangolo. Per usare un confine già caricato in QGIS, scegli il **Layer poligonale** e premi **Usa poligono del layer…**. GeoLichen usa i poligoni selezionati oppure tutti quelli del layer se la selezione è vuota. Compare un contorno blu.
3. Lascia spuntati i layer da scaricare. La **Carta geolitologica** del Geoportale nazionale è selezionata inizialmente.
4. Premi **Scarica i layer nell’area**. Le acquisizioni sono sequenziali; i dati già presenti negli archivi vengono riutilizzati quando hanno copertura completa.
5. Controlla lo stato di ciascun download. In **Sorgenti per l’analisi** verifica quali dati dell’area sono attivi o passa ai dati locali. Apri **Impostazioni avanzate layer** per configurare le sorgenti locali prioritarie. Se un download fallisce, apri **Stampa errore…** per leggere, copiare o stampare il dettaglio.
6. Cerca la località e analizza i record. Con **TINItaly automatico al buffer**, GeoLichen verifica al momento della creazione del buffer quali tessere DEM ufficiali sono disponibili sul disco e scarica quelle mancanti.

## Sentieri OSM

Attiva **Usa i sentieri OSM nell’analisi** e scegli la modalità in **Area di interesse e dati online**.

- **Scarica con il buffer**. GeoLichen cerca nell’archivio locale o scarica i percorsi quando crei il buffer o il corridoio. **Scarica i layer nell’area** si occupa delle altre carte selezionate.
- **Scarica per un’area di interesse**. Definisci l’area, seleziona la casella **Sentieri OSM** nell’elenco dei download e premi **Scarica i layer nell’area**. I buffer coperti riusano il layer dell’area.

Sotto **Visualizzazione**, in **Georeferenziazione Località**, trovi la modalità attiva e la copertura del buffer. Se il buffer esce dall’area scaricata, puoi preparare una zona diversa o passare alla modalità per buffer. Se il download fallisce, l’analisi può proseguire senza distanze dai sentieri. In modalità per buffer puoi riprovare dallo stesso pannello.

GeoLichen ritaglia la **Carta geolitologica** al poligono scelto, conserva il ritaglio sul disco e associa il campo `descrizione`. Quando un’area è interamente coperta da un ritaglio conservato, GeoLichen riusa quel file. Per le nuove richieste invia al servizio WFS pubblico del MASE solo il rettangolo che contiene l’area. [Fonte e campi](CARTE_PCN_CAMPI.md).

## Carte nazionali offline

Seleziona **Prepara carte nazionali offline…**. Al primo uso GeoLichen scarica la Carta litologica ISPRA e la unisce alla copia nazionale ufficiale del fitoclima MASE/CNR inclusa nel plugin. Il download della litologia richiede una connessione e può richiedere diversi minuti. GeoLichen salva il GeoPackage nel profilo QGIS, imposta il campo `descrizione` per la litologia e attiva **Usa fitoclima e litologia offline** nel progetto. Puoi riusare lo stesso comando in un altro progetto per caricare il file già conservato.

Usa **Usa archivio ambientale locale…** se hai già una copia del GeoPackage nazionale. Puoi anche scegliere separatamente una Carta fitoclimatica con `d_macrocli`, `d_macrocl1` e `d_macrocl2` oppure un file geolitologico poligonale con `descrizione`.

Se esci dall’area, ridisegna una zona adeguata e prepara i dati prima di proseguire. Anche se i vecchi layer sono ancora nel progetto, non vengono dichiarati corrispondenti a una nuova area senza verifica.

## Archivio ambientale locale

Con **Usa archivio ambientale locale…** apri un GeoPackage con `fitoclima`, `geologia` e `suoli`. GeoLichen rende disponibile il fitoclima dall’archivio. Per la geologia l’archivio è la terza sorgente, dopo il layer scelto dall’utente e la Carta geolitologica dell’area. Per il suolo l’archivio fornisce `PH_1M` quando manca il layer locale. Il file disponibile per GeoLichen copre l’Italia per il fitoclima e la Lombardia per geologia e suoli. Il valore di `PH_1M` descrive la media del pH nel primo metro della carta pedologica. Conserva il GeoPackage e salva il progetto per riusare i layer.

## Layer e campi

| Dato | Priorità utente | Altra sorgente disponibile |
| --- | --- | --- |
| Quote e terreno | DEM locali spuntati, nell’ordine della lista | Tessere numeriche TINItaly archiviate sul disco, con ricerca delle tessere mancanti alla creazione del buffer |
| Geologia | Layer e campo litologico scelti dall’utente | `descrizione` nella Carta geolitologica dell’area. In mancanza di copertura, `LITOLOGIA` nell’archivio ambientale, se aperto |
| Suolo | Layer e campo pH o classe di reazione scelti dall’utente | `PH_1M` nell’archivio ambientale, se aperto |
| Bosco e alberi | Layer forestale e relativo campo configurato | — |
| Fasce vegetazionali / Carta fitoclimatica | Carta poligonale locale con i campi fitoclimatici | Carta dell’area, GeoPackage o GeoJSON già conservato, oppure archivio ambientale |
| Sentieri OSM | Opzione **Usa i sentieri OSM nell’analisi** | Dati acquisiti con il buffer o per l’area di interesse, secondo la modalità scelta |

La carta fitoclimatica conserva le altre proprietà della fonte. Il termotipo del poligono alimenta il confronto indicativo con le fasce ITALIC. Le classi sono ordinali e il confronto non assegna punti GSS. I dataset mantengono fonte e attribuzione; il DEM e la carta vengono nascosti inizialmente sulla mappa, ma restano disponibili per il calcolo.

L’analisi step by step e quella automatica interpretano il cartellino allo stesso modo. Il substrato esplicito, quando riconosciuto, guida la scelta dei layer ecologici anche se i dati dell’area vengono cambiati. Quando il cartellino non fornisce un’indicazione sul substrato, GeoLichen può ricavarlo da un profilo ITALIC univoco e ne indica la fonte nel report. Un valore esplicito non classificabile rimane riportato con gruppo indeterminato. Il DEM fornisce la quota e la carta fitoclimatica aggiunge il contesto descrittivo.

Il campo **Substrato** accetta descrizioni come *granito*, *terriccio*, *sfagno*, *Fagus sylvatica* e abbreviazioni come *sax.*, *terr.*, *cort.* o *musc.*. Se il campo è vuoto o contiene un segnaposto come `n.d.` o `—`, GeoLichen può usare i campi specifici e le note associate al cartellino. Nelle note cerca indicazioni dirette, per esempio *raccolto su granito*. *Tra i massi* descrive il luogo e *roccia con muschio* può indicare più supporti. Per materiali come cemento, tegole o foglie viene riportato il testo originale e usata l’analisi ambientale generica. Il report indica la fonte e il motivo della scelta.

## Quanto durano

I layer temporanei dei sentieri e delle carte ambientali appartengono alla **sessione del progetto**. I ritagli scaricati delle due carte MASE e le tessere TINItaly restano sul disco del profilo QGIS. GeoLichen può ritrovare le carte anche dopo aver riaperto il progetto.

Per conservare i vettori usa **Esporta → Salva elementi come…** in QGIS. Conserva le attribuzioni. Alla riapertura puoi usare una carta fitoclimatica compatibile come dato locale. Per i sentieri, prepara nuovamente l’area. GeoLichen riusa gli archivi con copertura completa.

## Attese, limiti ed errori

Sopra circa 2.500 km² di rettangolo di richiesta, GeoLichen scarica quattro sottoaree in sequenza. Unisce e ritaglia le linee dopo aver completato tutte le richieste. Restano i tempi massimi, le pause dopo gli errori e le condizioni del fornitore. Per le acquisizioni estese consulta [Dresel](DRESEL_OSM.md). Il servizio fitoclimatico conserva i propri limiti.

**Annulla** interrompe il download in corso; le sorgenti già completate restano riconoscibili. Un errore non crea dati pronti fittizi. Se un servizio manca, riprova dopo la pausa o scegli esplicitamente layer locali/configurazioni che non richiedano quella sorgente. I limiti dei server non vengono azzerati dalla pulizia della cache.

La ricerca dei nomi delle località e dei profili ITALIC può ancora richiedere rete: è distinta dal download dei layer ambientali. I nuovi fornitori di layer dovranno usare questo stesso flusso di area, preparazione e verifica prima dell’analisi.

[Dresel e problemi di connessione](DRESEL_OSM.md) · [DEM](TINITALY_DEM.md) · [Carta fitoclimatica](FITOCLIMATICA.md) · [Cache](CACHE.md)
