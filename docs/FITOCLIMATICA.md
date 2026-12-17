# Carta fitoclimatica

GeoLichen usa la **Carta fitoclimatica d’Italia** come sorgente delle fasce vegetazionali, sia online sia offline.

1. In **Configurazione → Area di interesse e dati online**, disegna un rettangolo oppure scegli un layer poligonale.
2. Seleziona **Carta fitoclimatica** e premi **Scarica i layer nell’area**.
3. I poligoni vengono caricati in un layer temporaneo. In **Sorgenti per l’analisi** viene attivata **Carta dell’area (macroclima e termotipo)**.
4. Analizza buffer contenuti nell’area. I dati sono riutilizzati senza nuovi download per ogni record, punto manuale o corridoio.

Nell’anteprima, nel report e nella colonna **`fitoclima`** della griglia compare il macroclima (`d_macrocli`) insieme al suo termotipo. GeoLichen legge `d_macrocl1` per il Mediterraneo e `d_macrocl2` per il Temperato. In Val Camonica, per esempio, **Temperato · orotemperato**. Quando il macroclima è riconosciuto ma il termotipo manca, compare il solo macroclima. Gli altri attributi sono conservati.

## Carta locale

Se hai un GeoPackage già salvato, in **Sorgenti per l’analisi → Fitoclima** scegli **Carta locale già conservata** e apri il file. Se il layer è già nel progetto, puoi indicarlo in **Impostazioni avanzate layer → Fasce vegetazionali / Carta fitoclimatica → Carta fitoclimatica locale**. Il layer scelto qui ha precedenza sulla sorgente impostata per l’area.

La carta locale deve contenere poligoni con `d_macrocli`, `d_macrocl1` e `d_macrocl2` e avere un CRS valido. GeoLichen riconosce i campi e trasforma le coordinate dei candidati nel CRS del layer.

## Confronto con ITALIC

GeoLichen confronta le fasce di vegetazione compatibili con il termotipo e l’intervallo di fasce **1–6** riportato nel profilo ITALIC della specie. Un termotipo **orotemperato** corrisponde indicativamente alle fasce **4–5**. Se ITALIC indica **3–4**, il risultato è **Sovrapposizione parziale**. Il dettaglio compare nell’anteprima, nel report e nella colonna **`fit_italic`** della griglia. `veget_belt` contiene il termotipo e `belt_match` registra l’esito del confronto. L’esito è **Non valutabile** se manca un intervallo ITALIC completo o il termotipo non ha una corrispondenza.

| Termotipo | Fasce ITALIC indicative |
| --- | --- |
| Termomediterraneo | 1 |
| Mesomediterraneo | 1–2 |
| Supramediterraneo | 2–3 |
| Termotemperato | 2 |
| Mesotemperato | 2–3 |
| Supratemperato | 3–4 |
| Orotemperato | 4–5 |
| Criorotemperato | 5–6 |

Le associazioni sono una corrispondenza orientativa di GeoLichen basata sulle descrizioni della vegetazione. Gli intervalli comprendono fasce adiacenti per rappresentare le transizioni. Il confronto non assegna punti GSS e non esclude candidati. [Definizione delle fasce ITALIC](https://italic.units.it/index.php?id=57&procedure=help) · [Piani bioclimatici e vegetazione, ISPRA](https://www.isprambiente.gov.it/files/pubblicazioni/rapporti/cartanatura_rapporto_2017_274_gransasso_montilaga.pdf#page=17) · [Termotipi e piani altitudinali, CREA](https://rica.crea.gov.it/APP/cataloghi/download.php?action=catalogo_file&id=8&id_file=49#page=15)

## Archivio e servizio online

I vettori sono temporanei di sessione: per conservarli usa **Esporta → Salva elementi come…** e riaprili come dati locali. Ricaricare il plugin mantiene i dati del progetto attivo; una nuova sessione richiede una nuova preparazione o i dati esportati. Un archivio automatico completo può evitare la rete. Le vecchie carte conservate come GeoJSON possono essere riaperte con la scelta locale dedicata.

Il servizio restituisce poligoni e attributi WFS reali, non un’immagine WMS. Il percorso corretto è `/ms_ogc/WFS/Carta_fitoclimatica.map`, con **WFS maiuscolo**. Il server forza HTTPS verso HTTP; il pannello indica questo accesso pubblico HTTP. Si comunica soltanto l’area geografica, non specie o record; nessun controllo TLS di QGIS viene disabilitato.

Il client confronta il conteggio WFS con le feature ricevute e rifiuta risposte incomplete, campi mancanti, XML d’errore o geometrie inattese. I limiti sono 60 s e 50 MB per risposta, 5.000 feature e un milione di vertici. L’archivio del profilo `geolichen/fitoclimate` conserva data, copertura e provenienza senza ridatare i riusi. Il file temporaneo è una copia indipendente. Un errore mantiene la sorgente non pronta e non conferma punti.

Se il WFS segnala che il MASE non riesce a collegarsi al proprio database, un’area già coperta dall’archivio locale può essere ripreparata dal disco. Per un’area nuova serve una risposta vettoriale valida dal servizio.

Fonte: **MASE / Geoportale Nazionale — Carta fitoclimatica d’Italia**, autore indicato CNR, Istituto di ecologia e idrologia forestale; scala **1:250.000**, licenza **CC BY 4.0**, secondo i [metadati RNDT](https://geodati.gov.it/geoportale/visualizzazione-metadati/scheda-metadati?metadataid=m_amte:299FN3:2b8ed8fd-6ae1-4594-cd25-405c36569685). Conserva attribuzione e indicazione delle elaborazioni (ritaglio, trasformazione e conversione in GeoJSON). La griglia dei candidati non aumenta il dettaglio originario della carta. Dataset escluso dallo ZIP e dal repository del codice.

[Area di interesse](AREA_INTERESSE.md) · [Layer e ITALIC](LAYER_E_ITALIC.md) · [Cache](CACHE.md)
