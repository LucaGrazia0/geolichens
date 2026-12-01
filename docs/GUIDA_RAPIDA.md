# GeoLichen - Guida rapida

GeoLichen è un plugin per QGIS dedicato alla georeferenziazione dei dati lichenologici, con particolare attenzione ai **campioni d'erbario e alle segnalazioni storiche**. Aiuta a ricostruire la posizione di raccolte descritte attraverso nomi di località, quote e annotazioni, spesso prive di coordinate.

Partendo dalle informazioni originali, individua un'area sulla mappa e permette di rappresentarne il centro oppure di cercare i punti più compatibili con l'ecologia della specie e i dati ambientali disponibili. L'utente controlla la località e può scegliere il punto da confermare. Il risultato è una proposta documentabile, accompagnata dalle informazioni di incertezza previste dal metodo scelto.

Le schermate mostrano esempi di utilizzo: segui gli stessi passaggi scegliendo le tabelle, i layer e i campi del tuo progetto.

## 1. Installa e prepara i dati

### Requisiti

- **QGIS compatibile con il plugin:** l'intervallo dichiarato è 3.40–4.2. Consulta la [scheda di compatibilità](https://github.com/LucaGrazia0/geolichens/blob/main/docs/QGIS4_COMPATIBILITY.md) per le prove sui diversi sistemi. Le librerie necessarie sono normalmente incluse in QGIS.
- **Una tabella di record**, con nome scientifico e almeno località o comune; averli entrambi aiuta a distinguere i luoghi omonimi.
- **Un DEM e i layer ambientali pertinenti** per i confronti che vuoi eseguire. Il DEM contiene le quote del terreno.
- **Internet** per cercare le località con Photon, leggere i profili ITALIC e scaricare i sentieri OSM, salvo dati già archiviati. **Non serve una API key.**

### Installazione dal catalogo QGIS

Questa procedura sarà disponibile dopo la pubblicazione nel catalogo ufficiale:

1. Apri **Plugins → Gestisci e installa plugin**.
2. Nella scheda **Tutti**, cerca **GeoLichen**.
3. Selezionalo e premi **Installa plugin**.
4. Apri **Plugins → GeoLichen → GeoLichen**.

Se non compare, consulta [installazione e compatibilità](PROBLEMI_E_SOLUZIONI.md#installazione).

### Quali dati caricare e dove trovarli

Carica la tabella dei tuoi record e i dati che coprono l'area studiata. Per la Lombardia puoi partire da queste fonti, riprese dal capitolo 6 del manuale completo:

| Dato | Che cosa utilizzare | Fonte ed esempio da cercare |
| --- | --- | --- |
| Quote | Raster di quote in metri, non un'immagine della carta | [Geoportale Lombardia](https://www.geoportale.regione.lombardia.it/servizi): DTM 5 m o 20 m, secondo disponibilità |
| Geologia | Campo con la litologia, per esempio LITOLOGIA o LITHOLOGY | Geoportale: Carta geologica 1:250.000; [ISPRA CARG-GATE](https://www.isprambiente.gov.it/Media/carg/index.html): fogli CARG |
| Suolo | pH o classe di reazione, per esempio PH_H2O o REAZIONE | [ERSAF, cartografia dei suoli](https://www.ersaf.lombardia.it/territorio/cartografia-dei-suoli/): carte 1:50.000 o 1:250.000, secondo copertura |
| Bosco | Tipo forestale o specie, per esempio TIP_RL o TIPO_FORESTALE | [Cartografia forestale regionale](https://www.regione.lombardia.it/agricoltura/boschi-e-foreste/gestione-del-bosco-pianificazione-forestale/la-cartografia-forestale-regionale): perimetro del bosco e tipi forestali |
| Sentieri | Layer di linee dei percorsi | [ERSAF, Rete Escursionistica Lombarda](https://www.ersaf.lombardia.it/montagna/rete-escursionistica-della-lombardia/): Catasto REL; in alternativa OSM dal plugin |
| Fasce vegetazionali | Campo che descrive davvero la fascia, per esempio FASCIA_VEGETAZIONALE | Cartografia vegetazionale con legenda documentata; il manuale completo indica anche la Carta fitoclimatica d'Italia come fonte da valutare |

I nomi dei campi sono esempi: apri la tabella attributi e controlla i valori e la legenda della fonte. Un codice di unità pedologica non è un pH; una carta di uso del suolo, come DUSAF, non è automaticamente una carta delle fasce vegetazionali. Controlla sempre copertura, scala, data e CRS. Per altre regioni usa il relativo geoportale.

Puoi trascinare in QGIS GeoPackage, Shapefile e raster. Per uno Shapefile conserva insieme tutti i file del pacchetto. Per una tabella CSV senza coordinate usa **Layer → Aggiungi layer → Aggiungi layer testo delimitato → Nessuna geometria**; poi esporta una copia modificabile in **GeoPackage**. I layer non sono inclusi nel plugin. Altri dettagli sono nel [manuale completo](https://github.com/LucaGrazia0/geolichens/blob/main/docs/MANUALE_UTENTE.md).

## 2. Configura tabella e campi

Nel pannello scegli la sorgente corretta in **Tabella record**, poi apri **Configurazione layer e campi tabella record → Configura campi input**.

![Pannello principale di GeoLichen](immagini/01_pannello.png)

### I campi della tabella di input

Ogni voce va collegata alla colonna che contiene quell'informazione nei tuoi record. I nomi possono essere diversi: in uno Shapefile possono anche essere abbreviati. Prima di scegliere, apri la tabella attributi e leggi qualche riga.

| Voce da associare | Colonna da individuare: esempi |
| --- | --- |
| Identificativo | Codice univoco del campione: record_id, ID |
| Specie | Nome scientifico: scientific_name, taxon, specie |
| Comune | Comune di raccolta: municipality, comune |
| Località | Descrizione del luogo: locality, localita |
| Substrato | Supporto riportato nel cartellino: roccia, suolo, corteccia, legno, muschio |
| Roccia / albero | Litologia o specie arborea annotate nel record, se disponibili |
| Quota | Quota originale del cartellino, **in metri** |

Lascia vuote le voci assenti. Conserva descrizioni e coordinate originali; per lavorare usa una copia dei dati. Conferma con **OK**.

### I campi dei layer ambientali

Nei box **Geologia**, **Suolo**, **Alberi/Boschi** e **Fasce vegetazionali**, scegli prima il layer e poi il suo campo descrittivo o numerico. Sono dati del territorio, distinti dai campi del campione appena configurati. Spunta i DEM e ordinali per priorità.

GeoLichen suggerisce i campi riconosciuti. Controllali: se compare **Da confermare**, scegli dal menu il campo adatto. Per escludere un layer facoltativo lascia vuoto il menu **Layer**.

![Esempio di campo da confermare nel box Suolo](immagini/02_campi.png)

Per capire come ogni campo viene letto e confrontato con le esigenze della specie, consulta **[Layer ambientali e profilo ITALIC](LAYER_E_ITALIC.md)**.

### A cosa servono i sentieri OSM

**Usa dati sentieristici OpenStreetMap** scarica tramite Overpass i percorsi nell'area del buffer e li usa per valutare la distanza dei candidati dalla rete dei percorsi. Puoi anche selezionare layer sentieristici locali nel box **Accessibilità**. L'opzione **Mostra layer OSM scaricato** controlla se vedere sulla mappa le linee recuperate.

Il download può allungare l'analisi: al primo utilizzo o in una nuova zona il plugin deve interrogare i server. Le risposte già archiviate possono essere riutilizzate. In caso di server occupati l'attesa può arrivare a circa un minuto per server; non è il tempo del solo calcolo ecologico. OSM può essere incompleto e non certifica la percorribilità reale o storica. Vedere un sentiero sulla mappa di sfondo non significa che le sue linee siano state scaricate. Se compare un errore, consulta [sentieri e Overpass](PROBLEMI_E_SOLUZIONI.md#overpass).

![Opzione OSM e avviso sui tempi di download](immagini/03_sentieri.png)

**Salva il progetto QGIS** per conservare le associazioni. Dopo la lettura del record, apri **Profilo ITALIC** per controllare la specie riconosciuta e le sue informazioni ecologiche.

## 3. Scegli come ottenere il punto

| Modalità | Sceglila quando… |
| --- | --- |
| **Centroide** | Vuoi rappresentare il centro dell'area, senza confronto ecologico |
| **Step by step** | Vuoi esaminare sulla mappa i candidati e confermare tu il punto |
| **Automatica** | Vuoi controllare la località e lasciare al plugin la scelta del candidato al primo posto |

Se il luogo non viene trovato o l'area è sbagliata, segui [ricerca approfondita e strumenti manuali](https://github.com/LucaGrazia0/geolichens/blob/main/docs/PROBLEMI_E_SOLUZIONI.md#localita). Puoi definire un punto con raggio o una linea con distanza laterale, usando una fonte cartografica attendibile.

L'**analisi ecologica** crea una griglia nell'area, legge i dati disponibili per ogni punto e li confronta con cartellino e profilo della specie: per esempio quota, substrato, litologia e contesto ambientale. Combina Geografia, Terreno, Ambiente e Accessibilità in un punteggio **GSS**, poi ordina i candidati. La stella dorata indica il **rank 1**. I dati mancanti limitano il confronto; il punteggio non è una probabilità di aver trovato il luogo reale.

![La stella dorata distingue il rank 1 dagli altri candidati](immagini/04_rank1.png)

In **Visualizzazione** scegli **Punti candidati** per la griglia, **Suitability Surface** per la heatmap dell'idoneità oppure **Entrambi**. Lo zoom cambia la visualizzazione, non ricalcola l'analisi. Per i confronti con il territorio: [layer e ITALIC](LAYER_E_ITALIC.md). Per formule e significato dei risultati: [score, indicatori e incertezze](SCORE_E_INCERTEZZE.md).

### A. Centroide della località

Il centroide è il centro geometrico dell'area di ricerca. Non cerca il punto ecologicamente migliore.

1. Scegli la **Tabella record** e seleziona **una sola riga** nella tabella attributi.
2. Premi **Ricerca della località**, confronta le proposte sulla mappa e scegli quella corretta. Premi **Crea buffer** e controlla l'area evidenziata.
3. Premi il pulsante a destra di **Ricerca della località**, mostrato qui:

   ![Pulsante del centroide accanto alla ricerca della località](immagini/05_centroide.png)

4. Nella finestra **Centroide della località** controlla longitudine, latitudine e quota letta dal DEM.
5. Scegli le eventuali colonne di destinazione e premi **Salva centroide**. Puoi anche salvarlo soltanto nel layer dei punti confermati.
6. Controlla il punto sulla mappa e conserva i risultati seguendo le [indicazioni di salvataggio](PROBLEMI_E_SOLUZIONI.md#salvataggio).

Questa modalità non produce GSS o incertezza ecologica. Se manca la quota, consulta [controlli sul DEM](PROBLEMI_E_SOLUZIONI.md#dem).

### B. Analisi ecologica step by step

1. Scegli la **Tabella record** e seleziona **una sola riga** nella tabella attributi.
2. Premi **Ricerca della località**, scegli la proposta corretta e premi **Crea buffer**. Controlla che l'area sia coerente con le informazioni del campione.
3. Premi **Analisi ecologica step by step** e attendi la griglia valutata.
4. Nella finestra **Scelta del punto ecologico**, premi **Avanti**.
5. Clicca vicino al candidato che vuoi esaminare: il clic si aggancia a un punto calcolato.
6. Leggi rank, GSS e distanza dal clic. Premi **Riprova** per scegliere un altro candidato, **Esci** per interrompere oppure **Sì** per aprire la finestra candidato. **Sì non salva ancora il punto.**
7. Controlla coordinate, quota e colonne. Se mancano, usa **Crea le colonne mancanti**. Apri i dettagli per leggere le incertezze e la diagnostica.
8. Premi **Usa questo candidato**, verifica la riga e conserva i risultati seguendo le [indicazioni di salvataggio](PROBLEMI_E_SOLUZIONI.md#salvataggio).

Durante la scelta compare anche una breve anteprima con coordinate e incertezza. **Riprova** riusa la stessa griglia. Se non compaiono candidati, leggi [nessun punto compatibile](PROBLEMI_E_SOLUZIONI.md#nessun-punto).

### C. Analisi ecologica automatica

1. Seleziona **una sola riga** e controlla tabella, campi e layer.
2. Premi **Analisi ecologica automatica**: avvia una nuova ricerca della località per quel record.
3. Scegli la località corretta nella finestra proposta e conferma la creazione del buffer.
4. Attendi: il plugin calcola la griglia, sceglie il **rank 1** e scrive direttamente coordinate, quota e incertezze. Può creare le colonne mancanti se la tabella è modificabile.
5. Controlla il punto visibile in mappa e i valori nella riga; conserva i risultati seguendo le [indicazioni di salvataggio](PROBLEMI_E_SOLUZIONI.md#salvataggio).

Non si apre la finestra candidato e non è un'elaborazione di tutte le righe insieme. Annullare la scelta della località o un errore interrompe il salvataggio: consulta [nessun punto compatibile](PROBLEMI_E_SOLUZIONI.md#nessun-punto) o [scrittura dei risultati](PROBLEMI_E_SOLUZIONI.md#scrittura) secondo il messaggio.

## 4. Copia su altri record

1. Scegli la tabella destinataria e premi **Copia su altri record**.
2. Seleziona il punto sorgente già confermato e premi **Copia questo punto**.
3. Seleziona le righe destinatarie: **Ctrl** su Windows o **Cmd** su macOS per righe separate, **Maiusc** per un intervallo.
4. Controlla conteggio e colonne, premi **Continua**, leggi il riepilogo e conferma.
5. Verifica e salva i risultati.

La copia riusa la georeferenziazione e **non ricalcola l'ecologia**: usala solo quando i record documentano lo stesso luogo. Se mancano righe nell'elenco, consulta [filtri della copia](PROBLEMI_E_SOLUZIONI.md#copia).

## Se qualcosa non funziona

Apri **[Problemi e soluzioni](PROBLEMI_E_SOLUZIONI.md)** per selezione della riga, località, Overpass, DEM, lentezza, scrittura e salvataggio. Per tutti i dettagli operativi resta disponibile il [manuale completo](https://github.com/LucaGrazia0/geolichens/blob/main/docs/MANUALE_UTENTE.md).

