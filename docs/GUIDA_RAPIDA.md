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
| Fasce vegetazionali | Poligoni con `d_macrocli`, `d_macrocl1` e `d_macrocl2` | Carta fitoclimatica d’Italia dal servizio MASE o da un GeoPackage locale |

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

Nei box **Geologia**, **Suolo** e **Alberi/Boschi**, scegli il layer e il campo. Per le fasce usa la [Carta fitoclimatica](FITOCLIMATICA.md). Nel menu DEM scegli i raster locali o **TINItaly automatico al buffer**. I raster locali selezionati mantengono la priorità. [Come scaricare e usare il DEM](TINITALY_DEM.md).

GeoLichen suggerisce i campi riconosciuti. Controllali: se compare **Da confermare**, scegli dal menu il campo adatto. Per escludere un layer facoltativo lascia vuoto il menu **Layer**.

![Esempio di campo da confermare nel box Suolo](immagini/02_campi.png)

Per capire come ogni campo viene letto e confrontato con le esigenze della specie, consulta **[Layer ambientali e profilo ITALIC](LAYER_E_ITALIC.md)**.

### Prepara prima i dati online nell’area di interesse

Se vuoi usare i layer online, apri **Configurazione → Area di interesse e dati online**:

1. Premi **Definisci area di interesse…** e disegna un rettangolo che contenga la zona di lavoro, oppure usa un layer poligonale del progetto.
2. Scegli sentieri e/o carta fitoclimatica.
3. Premi **Scarica i layer nell’area**. Il pannello mostra lo stato di ogni layer e attiva le sorgenti pronte. Per indicare dati locali prioritari usa **Impostazioni avanzate layer**. Se un download fallisce, apri **Stampa errore…**.
4. Cerca e analizza i record con buffer contenuti nell’area. GeoLichen riusa sentieri e carta fitoclimatica. Quando crei il buffer, TINItaly verifica quali tessere DEM sono già archiviate sul disco e scarica quelle mancanti.

L’area dei dati e il buffer del record hanno scopi diversi: la prima prepara le sorgenti, il secondo delimita la ricerca del punto. Salva esplicitamente i layer temporanei se vuoi conservarli oltre la sessione. [Guida all’area di interesse](AREA_INTERESSE.md).

### A cosa servono i sentieri OSM

**Usa i sentieri OSM nell’analisi** valuta la distanza dei candidati dai percorsi. Scegli **Scarica con il buffer** se cambi spesso zona oppure **Scarica per un’area di interesse** per riusare lo stesso download. Il pannello di georeferenziazione mostra se il buffer è coperto. **Mostra layer OSM scaricato** visualizza le linee sulla mappa.

Il primo download dell’area può richiedere tempo; le analisi successive riusano il layer temporaneo senza interrogare nuovamente il server per ogni buffer. Le risposte già archiviate possono essere riutilizzate. Per aree grandi il download può richiedere più richieste consecutive; non è il tempo del solo calcolo ecologico. OSM può essere incompleto e non certifica la percorribilità reale o storica. Vedere un sentiero sulla mappa di sfondo non significa che le sue linee siano state scaricate. Se compare un errore, consulta [sentieri e Overpass](PROBLEMI_E_SOLUZIONI.md#overpass).

![Opzione OSM e avviso sui tempi di download](immagini/03_sentieri.png)

**Salva il progetto QGIS** per conservare le associazioni. Dopo la lettura del record, apri **Profilo ITALIC** per controllare la specie riconosciuta e le sue informazioni ecologiche.

## 3. Scegli come ottenere il punto

| Modalità | Sceglila quando… |
| --- | --- |
| **Centroide** | Vuoi rappresentare il centro dell'area, senza confronto ecologico |
| **Step by step** | Vuoi esaminare sulla mappa i candidati e confermare tu il punto |
| **Automatica** | Vuoi controllare la località e lasciare al plugin la scelta del candidato al primo posto |

Se il luogo non viene trovato o l'area è sbagliata, segui [ricerca approfondita e strumenti manuali](https://github.com/LucaGrazia0/geolichens/blob/main/docs/PROBLEMI_E_SOLUZIONI.md#localita). Puoi definire un punto con raggio o una linea con distanza laterale, usando una fonte cartografica attendibile.

Il cerchio di ricerca si adatta al tipo di località. Per un lago può estendersi oltre le rive usando le dimensioni fornite dal geocoder. [Raggi e regole del buffer automatico](MANUALE_UTENTE.md#regole-del-buffer-automatico).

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
2. Premi **Analisi ecologica step by step**. Se serve un buffer, GeoLichen apre la ricerca della località. Scegli la proposta corretta e premi **Crea buffer**.
3. Attendi la griglia. Un buffer già definito per la riga, anche manuale, viene riutilizzato.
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


Per i sentieri, in **Area di interesse e dati online** scegli la regione **Dresel — Europa** per l’Italia. [Copertura, servizio e licenze OSM](DRESEL_OSM.md). Il riquadro TINItaly è nascosto già dal caricamento; il DEM rimane disponibile per i calcoli e può essere mostrato di nuovo dal pannello Layer.

## Preparare cartellini ed elaborare i campioni in sequenza

In **Configurazione layer e campi tabella record → Prepara tabella campioni** apri Excel, CSV o una tabella già caricata. Lascia **Rileva il testo in tutte le colonne** per leggere cartellini con dati mescolati in una o più celle. Gli abbinamenti sono facoltativi. La tabella segue l’ordine del modello di erbario, con **Taxon**, **Località**, **Comune**, **Area cartellino**, **Substrato**, **Roccia**, **Forofita (epifiti)**, **Quota** e **Note**. Il GeoPackage conserva anche i dati originali e mostra quali campioni richiedono una verifica. I campi di output si popolano quando confermi la georeferenziazione.

Per esempio, «Monte Pornina, comune di Vione, 300 m a nord della malga, ca. 1900 m, su legno morto» diventa località «Monte Pornina, 300 m a nord della malga», comune «Vione», quota «ca. 1900 m» e substrato «legno morto». `gl_fonti_lettura` conserva la provenienza dei valori. Per informazioni nelle celle libere, indicazioni come «Taxon», «Habitat», «Data» o «Substrato» aiutano a risolvere letture ambigue.

Le trascrizioni con intestazioni come `specimenID`, `verbatimIdentification`, `locality`, `verbatim_substratum` e `verbatimElevation` sono riconosciute automaticamente. GeoLichen conserva il testo originale, traduce il lessico ecologico che riconosce in tedesco, inglese e latino e propone riferimenti per la ricerca dei toponimi. Copre i termini e le espressioni del suo dizionario. La colonna `gl_traduzione` segnala le normalizzazioni parziali. I codici d’erbario possono ripetersi e ogni riga ha un proprio `gl_id`.

Le coordinate trascritte restano in colonne separate dalle stime. GeoLichen legge i gradi, minuti e secondi quando sono univoci e può convertire UTM con zona e datum WGS84 espliciti. Le righe con coordinate riportate vanno in revisione prima di una nuova stima. Il campo `gl_import_note` indica anche le quote con unità o formato da chiarire.

Seleziona il GeoPackage in **Tabella record** e apri **Analisi ecologica → Punto più probabile · Analisi in sequenza**. Premi **Avvia / Riprendi** per calcolare il rank 1 e salvare coordinate, quota DEM, GSS e incertezze, una riga alla volta. La sequenza parte dalla riga selezionata e segue l’ordine dei campioni nella preparazione. Puoi anche scegliere **Solo le righe selezionate** o **Tutta la tabella**. L’opzione **Riprova i campioni rimasti da verificare** include i campioni senza esito. Quando avvii la sequenza, il riepilogo indica quante righe rientrano nella scelta, quante sono in coda, quante hanno già coordinate e quante richiedono una verifica manuale. I cartellini con avvisi di importazione e i risultati scartati richiedono una verifica manuale.

L’anteprima di cinque secondi mostra il punto e l’incertezza prima del salvataggio. **Pausa dopo il campione** salva il risultato corrente e ferma la coda. **Scarta risultato** lascia il campione **Da verificare** e ferma la coda. **Stop sequenza** interrompe il campione corrente e conserva i risultati già salvati. Una richiesta di rete già in corso può dover terminare prima che lo stop venga applicato.

Con **Passa al manuale**, disegna un punto con buffer o una linea con offset. GeoLichen calcola il rank 1 nell’area disegnata e prosegue al salvataggio. Se i filtri escludono tutti i candidati, la sequenza resta sul campione e puoi correggere l’area o confermare un punto manualmente.

Il servizio Photon pubblico usa cache e archivio delle località confermate durante la sequenza. Un endpoint Photon privato configurato può effettuare ricerche online. Attiva **Chiedi conferma per le località dubbie** per scegliere un candidato dal selettore o cercare un nome online per il campione corrente. I nomi alternativi e i riferimenti geografici del cartellino aiutano a trovare le località. Le descrizioni di un sentiero tra due luoghi propongono gli estremi per la verifica in mappa. Per riprendere dopo una correzione in tabella, imposta `gl_stato` su `In coda`.

Per campioni su legno morto, in **Impostazioni avanzate layer → Alberi / Boschi** puoi caricare un layer poligonale di rilievi positivi in **Rilievi di legno morto**. Il dato vale per i candidati che ricadono nei poligoni. La carta forestale fornisce un indizio indiretto.
