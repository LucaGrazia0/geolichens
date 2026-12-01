# GeoLichen - Guida rapida

**Versione 15.6.37**

Il percorso è: **carica i dati → seleziona una riga → cerca la località → scegli il punto → salva**.

Le schermate usano dati dimostrativi. I nomi dei tuoi file saranno diversi.

## 1. Installa e carica i dati

In QGIS apri **Plugins → Gestisci e installa plugin → Installa da ZIP** e scegli `geolichen-15.6.37.zip`. Se stai aggiornando, riavvia QGIS.

Serve una connessione per cercare località e profili ITALIC, salvo dati già archiviati.

Carica nel progetto:

- la **tabella dei record**, con specie e località; comune e quota originale sono utili;
- il **DEM**, che contiene le quote e deve coprire la zona studiata;
- i layer ambientali disponibili: **geologia, suoli, boschi e fasce vegetazionali**;
- i **sentieri locali**, se vuoi usarli.

Lavora su una copia dei record. Se parti da un CSV, fai tasto destro sulla tabella → **Esporta → Salva elementi come… → GeoPackage** prima di scrivere i risultati. Per trasferire uno Shapefile copia la cartella completa, non soltanto il `.shp`.

## 2. Scegli la tabella e configura i campi

Nel pannello **Georeferenziazione Località**, scegli la **Tabella record** corretta.

![Pannello principale di GeoLichen](immagini/01_pannello.png)

Apri **Configurazione layer e campi tabella record**:

1. In **Configura campi input**, associa le colonne a specie, località, comune e quota originale in metri, quando disponibili.
2. Nei box ambientali scegli il layer corretto. Spunta i DEM da usare.
3. Controlla il campo suggerito. Se compare **Da confermare**, scegli il campo dal menu.
4. Se non hai un dato adatto, lascia vuota la scelta del **Layer** corrispondente.

![Esempio di campo da confermare nel box Suolo](immagini/02_campi.png)

**Per il suolo:** un codice di unità pedologica non è un pH. Se trovi pH in acqua e pH in CaCl₂, scegli quale usare.

**Per i sentieri:** in **Accessibilità** seleziona il tuo layer locale. Per evitare le attese online, disattiva **Usa dati sentieristici OpenStreetMap**.

![Opzione OSM e avviso sui tempi di download](immagini/03_sentieri.png)

**Salva il progetto QGIS** per conservare le associazioni.

**Profilo ITALIC** mostra le informazioni ecologiche della specie usate nell’analisi.

## 3. Cerca la località

1. Nella tabella seleziona **una sola riga**: non basta posizionarsi dentro una cella.
2. Premi **Ricerca della località**.
3. Scegli il luogo corretto nell'elenco e controllalo sulla mappa.
4. Premi **Crea buffer**.

Il buffer è l'area in cui cercare i candidati. Il passo della griglia è automatico.

Se il luogo manca o è sbagliato, prova la ricerca approfondita oppure usa **Punto e linea manuali**. Non confermare una località diversa solo per proseguire.

## 4. Scegli il punto

Per iniziare usa **Analisi ecologica step by step**:

1. Attendi il calcolo e premi **Avanti**.
2. Clicca sulla mappa il candidato da esaminare.
3. Premi **Sì** per aprirlo, **Riprova** per cambiare punto oppure **Esci** per interrompere.

La **stella dorata** indica il **rank 1**, cioè il candidato al primo posto. Puoi scegliere anche un altro punto. Il **GSS** misura la compatibilità con i dati usati: un valore alto non garantisce la posizione reale.

![La stella dorata distingue il rank 1 dagli altri candidati](immagini/04_rank1.png)

In **Visualizzazione**, scegli **Punti candidati** per la griglia, **Suitability Surface** per la heatmap oppure **Entrambi**.

Altri percorsi:

- **Analisi ecologica automatica:** confermi la località, poi il plugin sceglie il rank 1 e scrive i dati nelle colonne previste.
- **Icona con mirino e simbolo verde:** propone il centro del buffer con la quota DEM disponibile, senza analisi ecologica.

## 5. Conferma e salva

Nella finestra del candidato:

1. Controlla coordinate, quota e colonne di destinazione.
2. Se mancano le colonne, usa il pulsante per crearle.
3. Controlla le due incertezze: **località** riguarda la georeferenziazione del luogo; **GeoLichen** descrive la dispersione dei candidati ecologici. Sono dati diversi.
4. Premi **Usa questo candidato**.
5. Verifica la riga e salva le modifiche della tabella, se pendenti.

Se vuoi longitudine e latitudine, verifica che la destinazione sia **EPSG:4326**: X è la longitudine, Y la latitudine. Non cambiare il CRS dei file per tentativi.

Salva il progetto. Per conservare un layer temporaneo dei punti confermati, esportalo in **GeoPackage**: il progetto da solo non salva i dati temporanei.

## 6. Copia su altri record

Premi **Copia su altri record**, scegli il punto sorgente e seleziona le righe destinatarie. Usa **Ctrl** su Windows o **Cmd** su macOS per più righe separate, **Maiusc** per un intervallo.

Controlla le destinazioni, premi **Continua** e conferma. La copia **non ricalcola l'ecologia**: usala per record che documentano lo stesso luogo.

## Se ti blocchi

| Problema | Cosa controllare |
| --- | --- |
| «Seleziona una riga» | Tabella corretta e una sola riga realmente selezionata. |
| Overpass fallisce o è lento | Usa i sentieri locali e disattiva il download OSM. |
| Nessun punto compatibile | Località, buffer, quota originale in metri e copertura del DEM. |

Per dettagli sugli score e sulle esportazioni, consulta il **manuale completo 15.6.37**.
