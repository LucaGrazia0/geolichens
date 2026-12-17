# GeoLichen - Problemi e soluzioni

[Torna alla guida rapida](GUIDA_RAPIDA.md)

Questi controlli riprendono i capitoli 4–12, 16, 19–21, 23, 25 e 26 del manuale utente. Lavora su una copia dei record e controlla il messaggio completo prima di ripetere l'operazione.

## Scegli il problema

- [GeoLichen non compare o non si carica](#installazione)
- [La riga selezionata non viene riconosciuta](#selezione)
- [La località manca o è sbagliata](#localita)
- [Non esistono candidati compatibili](#nessun-punto)
- [Manca la quota DEM](#dem)
- [Overpass o il download sentieri fallisce](#overpass)
- [L'analisi è lenta](#lentezza)
- [Il campo ambientale è da confermare](#campi)
- [Le colonne non si creano o i valori non si scrivono](#scrittura)
- [Le coordinate sembrano sbagliate](#coordinate)
- [La copia mostra poche righe](#copia)
- [I risultati scompaiono alla riapertura](#salvataggio)
- [Compare un errore SSL o manca ITALIC](#italic)

<a id="installazione"></a>

## GeoLichen non compare o non si carica

1. La ricerca nel catalogo funziona dopo la pubblicazione e approvazione del plugin. La presenza su GitHub non equivale alla presenza nel catalogo QGIS.
2. In **Plugins → Gestisci e installa plugin** controlla che il repository ufficiale sia abilitato e che QGIS sia compatibile con i metadati del plugin.
3. Se distribuito come sperimentale, controlla **Impostazioni → Mostra anche i plugin sperimentali**.
4. Se è installato, verifica che sia abilitato. In caso di errore di caricamento annota il testo e consulta la [compatibilità](https://github.com/LucaGrazia0/geolichens/blob/main/docs/QGIS4_COMPATIBILITY.md).

<a id="selezione"></a>

## «Seleziona una riga nella tabella»

Scegli la sorgente corretta in **Tabella record**. Apri la sua tabella attributi e seleziona un elemento usando la selezione delle righe QGIS: posizionarsi dentro una cella non basta. Il pannello deve indicare **1 riga selezionata**.

Per l'analisi lascia selezionata una sola riga. Se più tabelle hanno selezioni, scegli esplicitamente quella corretta nel menu. La selezione multipla serve alle destinazioni del comando di copia.

<a id="localita"></a>

## La località non viene trovata o è sbagliata

1. Controlla le associazioni di **Comune** e **Località**, la grafia e l'area geografica impostata. Non modificare la descrizione originale senza conservarla.
2. Distingui **nessuna corrispondenza** da **timeout/servizio non disponibile**. Un problema online non dimostra l'assenza del luogo.
3. Prova **Cerca altre località**, la ricerca approfondita o l'archivio delle località confermate. Valuta l'espansione per località di confine e controlla le proposte sulla mappa.
4. Se serve, annulla e apri **Punto e linea manuali**. Con **Punto manuale + buffer** imposta un raggio in metri e scegli il centro sulla mappa.
5. Per un corridoio usa **Linea manuale + offset**: almeno due vertici con clic sinistro, fine con clic destro. L'offset è la distanza per lato, non la larghezza totale.

Usa una fonte cartografica documentata per la scelta manuale. Se non hai un riferimento attendibile, lascia il record da approfondire. Cambiare area invalida i candidati precedenti: ricalcola prima di confermare.

<a id="nessun-punto"></a>

## «Nessun punto compatibile»

Leggi il dettaglio delle esclusioni. Se tutti i punti sono esclusi per quota, controlla soprattutto il campo della quota originale, l'unità in metri, il DEM e la sua copertura. Verifica anche località, buffer, campi ambientali e fasce vegetazionali.

Il campo quota non deve essere associato all'ID del record o alla quota DEM di una precedente elaborazione. Controlla sul raster qualche valore con gli strumenti QGIS. Correggi i dati o il collegamento effettivamente sbagliato e ripeti l'analisi; non inventare valori per superare i filtri. Un risultato vuoto non prova l'assenza della specie.

<a id="dem"></a>

## Quota DEM vuota o non plausibile

Controlla che il raster sia selezionato, copra il punto e contenga quote del terreno in metri. Verifica CRS, celle NoData e priorità dei DEM. Un'ortofoto o una mappa a colori non sostituisce un DEM.

Alcune tessere ufficiali TINItaly, come quella di Trieste, sono ritagliate rispetto al quadrante del catalogo. GeoLichen conserva il GeoTIFF intero distribuito da INGV e verifica la copertura effettiva del buffer e del margine necessario per pendenza ed esposizione. Se parte dell’area resta fuori, puoi rivedere il perimetro di ricerca in base alla fonte del record oppure usare un DEM locale che copra l’intera area.

Se nessun raster fornisce un valore valido, la quota resta vuota/NULL. Non convertirla in zero. Anche nel percorso centroide la quota dipende da un campione DEM disponibile.

<a id="overpass"></a>

## Sentieri OSM: HTTP 502, 503, 504 o timeout

Questi messaggi indicano un download fallito o un server indisponibile; non dimostrano che nell'area non esistano sentieri. Lo sfondo della mappa è indipendente dai vettori usati nell'analisi.

GeoLichen usa l’istanza regionale Dresel selezionata. Dopo errori temporanei applica pause progressive. Le aree grandi vengono suddivise in quattro richieste consecutive. Con 406 o 429 attendi la pausa segnalata.

Il plugin può riusare risposte complete con copertura verificata: cache fresca per 24 ore e, dopo un errore, archivio fino a 30 giorni con avviso di età. Gli archivi su disco restano dopo la chiusura di QGIS. Per preparare una zona senza archivio utilizzabile, il servizio deve rispondere al download.

Apri **Area di interesse e dati online → Stampa errore…** per leggere, copiare o stampare il dettaglio. Se mancano i sentieri preparati, l’analisi ecologica può continuare senza la distanza dai percorsi.

<a id="lentezza"></a>

## L'analisi è lenta

Apri **Plugins → GeoLichen → GeoLichen — Performance e robustezza**. Confronta **download_sentieri_osm** e **Calcolo ecologico** per distinguere l’acquisizione dei dati dal lavoro del motore. Sotto il totale ecologico trovi griglia, indice dei sentieri, campionamento e punteggi, raffinamento, graduatoria, incertezza e creazione dei layer. I tempi delle fasi sono già compresi nel totale. Sotto **Campionamento e punteggi** trovi il dettaglio della griglia iniziale per quota DEM, pendenza ed esposizione, singoli layer, distanze dal bosco e dai sentieri, score ecologico e GSS. Ogni riga somma le chiamate svolte in un’analisi. Il JSON riporta anche il numero di chiamate per operazione. Il raffinamento riusa l’indice di questo buffer e comprende il campionamento e i punteggi dei nuovi candidati.

Controlla estensione del buffer, numero dei candidati e posizione dei file. Preferisci dati pertinenti su disco locale; per molte analisi nella stessa regione puoi preparare layer sentieristici locali. Prova **Punti candidati** se vuoi evitare la produzione della superficie; la scelta di visualizzazione non cambia la formula degli score. Non ridurre arbitrariamente l'area solo per accelerare.

<a id="campi"></a>

## Campo ambientale «Da confermare» o non riconosciuto

Apri la tabella attributi, controlla alcuni valori e la legenda, poi scegli il campo corretto dal menu. Se esistono più campi plausibili, il riconoscimento automatico richiede una scelta. Per pH in acqua e in CaCl₂ verifica il metodo della fonte.

Per campi con soli codici, usa la tabella di decodifica della fonte per preparare una descrizione interpretabile, conservando il codice originale. Non usare il codice di un'unità come pH. Salva il progetto per conservare le associazioni e riesegui l'analisi dopo una modifica.

<a id="scrittura"></a>

## Impossibile creare colonne o scrivere i risultati

Controlla permessi e modificabilità della sorgente. Per CSV o altri formati non modificabili, esporta una copia in **GeoPackage** e sceglila in **Tabella record**, poi ricontrolla i campi input.

Nella finestra candidato usa **Crea le colonne mancanti** oppure scegli campi numerici distinti per X, Y, quota e due incertezze. Premere questo comando modifica la struttura della tabella anche se poi annulli il candidato. Se il layer era già in modifica, salva le modifiche con QGIS.

Nel percorso guidato **Sì** apre la finestra candidato; la scrittura avviene con **Usa questo candidato**. Nel percorso automatico controlla il messaggio finale e i cinque valori della riga.

<a id="coordinate"></a>

## Coordinate fuori posizione o numeri inattesi

Per longitudine/latitudine servono WGS84 **EPSG:4326**, X = longitudine e Y = latitudine. Numeri UTM come 500000 sono metri, non gradi. Il CRS del progetto non trasforma automaticamente gli attributi già scritti.

Nella conferma ecologica e nella copia, X/Y seguono il CRS valido della sorgente/destinazione. Il centroide propone longitudine/latitudine WGS84; il layer dei punti confermati conserva coordinate geografiche. Controlla origine e unità prima dell'esportazione.

**Assegnare un CRS non riproietta le coordinate.** Se conosci il CRS reale e devi trasformare le geometrie, esporta una copia con il CRS di destinazione. Vecchie colonne X/Y potrebbero dover essere ricalcolate dalla geometria trasformata. Per un progetto lombardo EPSG:32632 può servire alla visualizzazione metrica; non è equivalente a EPSG:4326.

<a id="copia"></a>

## La copia mostra poche righe

Controlla il filtro **Mostra solo righe con la stessa località e lo stesso comune** e il testo di ricerca. Il record sorgente viene escluso dalle destinazioni. Disattiva il filtro per vedere altre righe, poi selezionale manualmente e verifica il conteggio: il filtro non le seleziona da solo.

Le righe nascoste dai filtri sono escluse dalla copia. Condividere il nome di una località non basta per attribuire automaticamente lo stesso punto a tutti i campioni.

<a id="salvataggio"></a>

## Non ritrovo i risultati dopo la riapertura

Salva le modifiche della tabella e **esporta il layer in memoria dei punti confermati in GeoPackage**; poi salva il progetto. Salvare soltanto il progetto non conserva gli elementi dei layer temporanei. Ripeti il salvataggio dei punti dopo nuove conferme.

Spostando il progetto su un altro computer trasferisci anche le sorgenti e riconnetti i percorsi. Le associazioni salvate nel progetto non includono i file dei layer; le cache appartengono al profilo QGIS del computer.

<a id="italic"></a>

## Profilo ITALIC mancante o errore SSL

Verifica nome scientifico, connessione e taxon riconosciuto nel **Profilo ITALIC**. I dati mancanti non vanno sostituiti con preferenze inventate. Una scala ecologica ordinale non è un pH di laboratorio.

Se QGIS mostra un errore di certificato HTTPS, scegli **Abort**, senza salvare un'eccezione. Verifica le impostazioni di rete e certificati QGIS o chiedi assistenza al responsabile della rete. Un profilo già archiviato può essere usato quando il recupero è disponibile, con eventuale avviso di età.

## Se il problema resta

Attiva **Registra dettagli diagnostici** nella finestra Performance e consulta **Visualizza → Pannelli → Messaggi di log → GeoLichen**. Per una [segnalazione su GitHub](https://github.com/LucaGrazia0/geolichens/issues) indica sistema operativo, versione QGIS e GeoLichen, comando premuto e testo dell'errore. Rimuovi dati riservati dai report prima di condividerli.

[Torna alla guida rapida](GUIDA_RAPIDA.md) · [Score e incertezze](SCORE_E_INCERTEZZE.md)

### Servizio Dresel dalla 15.6.39

Controlla **Area di interesse e dati online → Servizio / regione OSM**. Per l’Italia usa **Europa**. Un risultato vuoto può indicare una regione sbagliata. Dopo 429 o 504 attendi la pausa indicata, senza riavviare continuamente l’analisi. [Servizio, copertura e licenze](DRESEL_OSM.md). I riferimenti ai due server precedenti descrivono le vecchie versioni.
