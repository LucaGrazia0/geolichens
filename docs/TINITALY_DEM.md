# DEM TINItaly alla creazione del buffer

In **Configurazione → Area di interesse e dati online → DEM**, scegli **TINItaly automatico al buffer**. GeoLichen verifica l’archivio quando crei un buffer automatico, un punto manuale o un corridoio da una linea. La preparazione dell’area comune scarica i sentieri e la carta fitoclimatica.

GeoLichen usa le [tessere ufficiali INGV di TINItaly 1.1](https://tinitaly.pi.ingv.it/Download_Area1_1.html). Sono quadrati nominali di 50 × 50 km e i loro GeoTIFF contengono quote Float32 a 10 m in EPSG:32632, con bordi sovrapposti. Il primo download di una tessera può richiedere decine di megabyte. GeoLichen conserva il GeoTIFF intero. Se un buffer attraversa un confine, recupera solo le tessere mancanti e le combina per la zona da campionare.

Le tessere restano sul disco dopo la chiusura di QGIS, nella cartella `geolichen/tinitaly_dem` del profilo attivo. I layer DEM gestiti sono nascosti sulla mappa e restano disponibili per quota, pendenza ed esposizione. La pulizia standard della cache conserva i DEM. L’opzione **Includi DEM e carte automatici non in uso** può rimuovere i file non protetti.

I raster locali già scelti mantengono la priorità. Per usarli da soli scegli **DEM locali già caricati**. Per aprire un GeoTIFF TINItaly conservato altrove scegli **TINItaly locale già conservato**. Il download automatico usa HTTPS con proxy e controlli di QGIS e verifica formato, CRS e copertura prima di usare la tessera.

Fonte: Tarquini S., Isola I., Favalli M., Battistini A., Dotta G. (2023), TINITALY 1.1, INGV, [DOI](https://doi.org/10.13127/tinitaly/1.1), **CC BY 4.0**. Dieci metri è la dimensione delle celle, non una garanzia di accuratezza. Conserva citazione e attribuzione quando esporti.

[Flusso comune dei dati online](AREA_INTERESSE.md) · [Cache](CACHE.md) · [Manuale](MANUALE_UTENTE.md)
