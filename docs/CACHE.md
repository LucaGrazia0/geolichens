# Svuotare la cache di GeoLichen

La cache conserva risposte e dati già scaricati per ridurre le attese. Resta sul computer dopo la chiusura di QGIS. Puoi liberare spazio con **Configurazione layer e campi tabella record → Cache dei download → Svuota cache…**.

## Come fare

1. Attendi che eventuali analisi o download siano terminati.
2. Premi **Svuota cache…**. La finestra mostra quanti file possono essere rimossi e la loro dimensione.
3. La selezione iniziale comprende solo le risposte **Photon**, **OSM** e **ITALIC**. Se vuoi, abilita **Includi DEM e carte automatici non in uso**.
4. Controlla l’anteprima e premi **Svuota cache selezionata**, oppure **Annulla** per conservare tutto.
5. Il pannello riporta file rimossi, dimensione e file conservati. Le prossime ricerche potranno richiedere nuovi download e più tempo.

Non viene cancellato alcun file semplicemente aprendo la finestra, aggiornando o installando il plugin.

## Che cosa può essere eliminato

| Categoria | Contenuto | Selezionata inizialmente |
| --- | --- | --- |
| Località Photon | Risposte automatiche alle ricerche | Sì |
| Sentieri OSM | Risposte Overpass e coperture archiviate | Sì |
| Geometrie località OSM | Risposte geometriche alle ricerche | Sì |
| Risposte ITALIC | Cache dei profili scaricati | Sì |
| DEM automatici | GeoTIFF e metadati non usati/protetti | No |
| Carte fitoclimatiche automatiche | GeoJSON e metadati non usati/protetti | No |

La ricerca riguarda soltanto file con nomi previsti nelle cartelle dedicate del **profilo QGIS corrente**. Non attraversa altre cartelle, collegamenti simbolici o archivi ZIP delle versioni.

## Che cosa resta protetto

- File caricati nel progetto corrente, anche se nascosti sulla mappa, e dipendenze raster di VRT locali.
- Aree DEM e fitoclimatiche conservate manualmente e i percorsi manuali ricordati nel progetto e nel profilo.
- Metadati e file associati ai dati protetti.
- Tabelle, layer di lavoro, record, punti e località confermati.
- Indici e snapshot ITALIC, configurazioni, associazioni dei campi e risultati dell’analisi corrente.

Per questo il totale eliminabile può essere inferiore alla dimensione complessiva della cartella cache. Le aree salvate manualmente fuori dalla cache non rientrano nella pulizia. Gli altri progetti che usano archivi automatici non caricati nel progetto corrente potrebbero richiederne nuovamente il download: per questo DEM e carte richiedono una scelta esplicita.

Un file nuovo, modificato o diventato protetto dopo l’anteprima viene conservato. Errori di accesso non vengono conteggiati come eliminazioni riuscite. La chiusura del plugin annulla una pulizia ancora in attesa.

## Quando usarla

Usala per liberare spazio o richiedere nuovamente risposte online. **Non risolve da sola errori 502 o indisponibilità dei server** e non azzera le pause di Overpass: eliminare risposte utilizzabili può aumentare le attese successive. I dati eliminati saranno acquisiti nuovamente solo quando una ricerca ne avrà bisogno e il fornitore sarà disponibile.

[Manuale utente](MANUALE_UTENTE.md) · [DEM](TINITALY_DEM.md) · [Carta fitoclimatica](FITOCLIMATICA.md)
