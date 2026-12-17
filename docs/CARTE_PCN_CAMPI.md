# Carte PCN: campi e possibilità di integrazione

## Verifica dei tre WFS l’11 dicembre 2026

Le richieste di poligoni sul Carso triestino sono terminate con un errore del database cartografico MASE per fitoclimatica, geolitologica e geologica. Lo stesso errore è comparso nelle prove in Val Camonica per fitoclimatica e geolitologica. Il catalogo della Carta geologica risponde con `GE.CARTAGEOLOGICA`, ma la risposta con le geometrie contiene un’eccezione. GeoLichen può usare la Carta fitoclimatica nazionale già salvata e i ritagli geolitologici conservati sul disco. [Uso offline](AREA_INTERESSE.md#carte-nazionali-offline).

## Download in GeoLichen

Da GeoLichen 15.6.60 la **Carta geolitologica** è disponibile in **Area di interesse e dati online → Scarica i layer nell’area**. Il plugin confronta il numero di poligoni scaricati con il conteggio WFS e ritaglia le geometrie al poligono di lavoro. Per i buffer che ricadono nell’area usa automaticamente `descrizione`, con precedenza per un eventuale layer locale scelto nelle **Impostazioni avanzate layer**. [Istruzioni dell’area di interesse](AREA_INTERESSE.md).

## Prova del 10 dicembre 2026 in Val Camonica

Un ritaglio da 10,40 a 10,46° E e da 46,19 a 46,24° N ha restituito poligoni di entrambe le carte del Geoportale nazionale. La richiesta ha usato il servizio WFS 1.1.0 su HTTP, con rettangolo espresso come longitudine e latitudine (`CRS84`). Le risposte sono state ritagliate al rettangolo ed esportate in un GeoPackage di prova.

| Carta | Campi e uso |
| --- | --- |
| Geolitologica, `GE.CARTAGEOLITOLOGICA` | `legenda_li` riporta la classe generale, come «Rocce intrusive». In Geologia / Litologia, selezionare `descrizione` per il confronto ecologico: il campione contiene descrizioni più precise, come «Graniti e granodioriti» e «Tonaliti e subordinatamente dioriti». |
| Ecopedologica, `GE.CARTAECOPEDOLOGICA` | `wrb1a` e `descriz_2` descrivono unità e tipi di suolo. Lo schema WFS verificato non espone un campo pH o una classe di reazione utilizzabile direttamente per lo score. |

[WFS geolitologico PCN](http://wms.pcn.minambiente.it/ogc?map=/ms_ogc/wfs/Carta_geolitologica.map&SERVICE=WFS&VERSION=1.1.0&REQUEST=DescribeFeatureType&TYPENAME=GE.CARTAGEOLITOLOGICA) · [Carta ecopedologica d’Italia, metadati MASE](https://geodati.gov.it/geoportale/visualizzazione-metadati/scheda-metadati?metadataid=m_amte%3A299FN3%3A3291bd68-7059-4c5a-8074-f33989c46e7d)

## Prima verifica dei servizi

Verifica del 1 dicembre 2026 sui tre servizi indicati per GeoLichen. Questa nota documenta la verifica; la versione 15.6.42 non scarica automaticamente questi layer.

| Carta | Campi individuati | Utilità per GeoLichen | Limite della verifica |
| --- | --- | --- | --- |
| Geolitologica, `GE.CARTAGEOLITOLOGICA` | `legenda_li` | Descrizione della classe litologica. Lo stile distingue 23 classi, tra cui «Calcari e dolomie», «Marne e marne calcaree», «Rocce intrusive». | Campo e classi verificati nello stile ufficiale WMS, non in una tabella di feature scaricata. |
| Geologica, `GE.CARTAGEOLOGICA` | `formazione`, `colore` | `formazione` è il candidato descrittivo da valutare; `colore` è usato come codice di legenda, non come pH o misura chimica. | Riferimenti trovati nella risposta ufficiale GetStyles. La risposta contiene XML malformato: schema, valori completi e geometrie vanno verificati prima di un importatore. |
| Fitoclimatica, `SU.CARTA_FITOCLIMATICA` | `TERMOTIPO`, `OMBROTIPO`, `BIOCLIMA`, `CLASSE` e descrizioni `D_*`, documentati nel catalogo; lo stile richiama anche `d_4regioni`, `d_bioclima`, `d_classe`, `d_macrocli`. | Possibile contesto bioclimatico, da interpretare separatamente dalle fasce altitudinali attualmente usate. | Elenco documentato nel RNDT e riferimenti nello stile. Non è stato possibile verificare una feature scaricabile; anche questa risposta GetStyles contiene testo malformato. |

## Aggiornamento del 3 dicembre 2026: fitoclimatica funzionante

La verifica diretta ha individuato un percorso differente e sensibile alle maiuscole: `/ms_ogc/WFS/Carta_fitoclimatica.map`. Qui DescribeFeatureType espone realmente `d_macrocl1`, `d_macrocl2` e gli altri attributi; GetFeature restituisce poligoni GML2. Il vecchio percorso `/wfs/` minuscolo continua a restituire l’errore osservato il 1 dicembre. Nel campione alpino `d_macrocl1` vale `crioromediterraneo` e `d_macrocl2` vale `criorotemperato`.

La 15.6.43 integra la sola carta fitoclimatica, con acquisizione automatica/manuale e contesto descrittivo per candidato. Non converte questi valori in fasce altitudinali. Il server forza HTTPS verso HTTP; la sorgente pubblica HTTP viene indicata esplicitamente. [Istruzioni e limiti](FITOCLIMATICA.md). Le verifiche precedenti sulle altre carte rimangono storiche e non dimostrano l’indisponibilità di ogni possibile percorso alternativo.

## Stato dei servizi nelle prove del 1 dicembre

I GetCapabilities rispondono, ma le prove WFS DescribeFeatureType non restituiscono uno schema utile e GetFeature restituisce un errore di connessione al database del fornitore. Un HTTP 200 non indica necessariamente un download riuscito: può contenere un ServiceExceptionReport. Per questo la presenza della mappa e della legenda non basta a rendere affidabile un’acquisizione automatica.

Il DEM usa invece un WCS di quote numeriche. Le carte ambientali richiedono geometrie e attributi vettoriali ottenuti da WFS o da un archivio ufficiale, da ritagliare localmente. Non si possono usare i colori dell’immagine WMS come se fossero pH o litologia.

## pH e classificazione ecologica

**Nessun campo pH è stato verificato nei tre servizi.** L’elenco documentato della carta fitoclimatica contiene classi climatiche; le altre due carte forniscono informazioni geologiche. Una classe litologica non fornisce un pH numerico del suolo.

Per il pH occorre una fonte pedologica con attributi o analisi chimiche, relativa profondità e metodo di misura. Per la Lombardia, ERSAF pubblica carte dei suoli con banca dati associata tramite il Geoportale regionale e LOSAN. Il nome esatto del campo e l’eventuale collegamento fra unità cartografica e analisi vanno controllati sui dati scaricati: un codice di unità pedologica non è un pH.

Una futura integrazione dovrà mantenere sconosciute o miste le classi non interpretabili con sicurezza: la sola etichetta di roccia intrusiva o metamorfica è troppo generica per imporre una reazione del substrato. I tematismi climatici richiedono un adattatore esplicito, non un’associazione automatica alle fasce vegetazionali. Queste cautele evitano di trasformare categorie cartografiche ampie in filtri ecologici rigidi.

Anche la scala limita l’uso: geolitologica e geologica sono a 1:500.000, fitoclimatica a 1:250.000. Una griglia di candidati più fitta non aumenta il dettaglio originario delle carte.

## Fonti e passaggi successivi

- [Stile ufficiale geolitologico — GetStyles](https://wms.pcn.minambiente.it/ogc?map=/ms_ogc/WMS_v1.3/Vettoriali/Carta_geolitologica.map&SERVICE=WMS&VERSION=1.1.1&REQUEST=GetStyles&LAYERS=GE.CARTAGEOLITOLOGICA).
- [Stile ufficiale geologico — GetStyles](https://wms.pcn.minambiente.it/ogc?map=/ms_ogc/WMS_v1.3/Vettoriali/Carta_geologica.map&SERVICE=WMS&VERSION=1.1.1&REQUEST=GetStyles&LAYERS=GE.CARTAGEOLOGICA).
- [Carta fitoclimatica: metadati RNDT e campi](https://geodati.gov.it/geoportale/visualizzazione-metadati/scheda-metadati?metadataid=m_amte:299FN3:2b8ed8fd-6ae1-4594-cd25-405c36569685).
- [ERSAF: I suoli della Lombardia e accesso alle banche dati](https://www.ersaf.lombardia.it/territorio/i-suoli-della-lombardia/).

Prima di implementare l’acquisizione: recuperare una fonte vettoriale funzionante, verificare schema e campioni, licenza e attribuzione di ciascuna carta, quindi definire le corrispondenze con i parametri ecologici. La licenza documentata per la fitoclimatica è CC BY 4.0; non viene estesa automaticamente alle altre carte. I dati non saranno inclusi nello ZIP del plugin né caricati nel repository.

[Layer e ITALIC](LAYER_E_ITALIC.md) · [DEM e buffer manuali](TINITALY_DEM.md)
