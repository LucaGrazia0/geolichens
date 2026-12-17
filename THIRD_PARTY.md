# Dependencies and external services

Original GeoLichen source code is released under the MIT License, copyright 2026 Luca Grazia (see LICENSE).
The source imports Python's standard library, QGIS/PyQt, NumPy and GDAL/OGR.
These dependencies are supplied by QGIS and retain their own licenses; no
third-party library or compiled extension is vendored in this repository.

## ITALIC

[ITALIC — The information system on Italian lichens](https://italic.units.it/)
is an external resource from the University of Trieste. The plugin queries
its v2 API and taxon pages at runtime. Responses retain their original rights.
No ITALIC dataset, local taxon index, cached response or image is distributed.
The developer tool `tools/build_italic_index.py` can optionally build a private
local index; it is not run during installation or startup. Its generated data
are ignored by Git and excluded by the release builder. Verify the applicable
terms before using or redistributing external data.

## Other services and user data

- [OpenStreetMap contributors](https://www.openstreetmap.org/copyright): data
  accessed through Overpass; observe ODbL and attribution requirements when
  distributing derived datasets. No downloaded OSM dataset is bundled.
- [Photon](https://github.com/komoot/photon) is queried as an external OSM-based
  geocoding service; no Photon server code or dataset is bundled. Its public
  [demo](https://photon.komoot.io/) is for moderate use without availability
  guarantees. The URL is configurable for an appropriate private/self-hosted service.
  [Dresel Overpass](https://ovp.dresel.systems/faq.html) supplies the selected regional OSM extract (Europe by default), subject to fair use, rate limits and availability; no server code or dataset is bundled. Legacy archives downloaded from overpass-api.de or Private.coffee retain their original provenance.
  Requests identify GeoLichen. The public Nominatim endpoint is not used.
- Specimen records, regional dictionaries, and the user's environmental layers and DEMs
  retain their own licenses. The public MASE/CNR dataset below is included separately.

## Interface image

`gui/icons/locality_centroid.png` is the image supplied by the project owner for
the locality-centroid action. The original PNG is embedded unchanged as a UI
asset. It is not an environmental or specimen dataset. The original creator
and asset license have not been independently documented; the project owner
must confirm distribution rights before QGIS catalogue submission.

The repository contains plugin source, documentation, the interface image,
license and developer scripts. Test scripts generate disposable artificial
input at runtime.


## Optional TINITALY 1.1 elevation data

Tarquini S., Isola I., Favalli M., Battistini A., Dotta G. (2023). TINITALY, a digital elevation model of Italy with a 10 meters cell size (Version 1.1). INGV. https://doi.org/10.13127/tinitaly/1.1. Dataset license: CC BY 4.0.

Optional user-triggered WCS GetCoverage requests send the requested area in EPSG:32632 to tinitaly.pi.ingv.it. The service supplies native numeric elevations, not WMS display pixels. Data are downloaded to the QGIS profile cache or exported to a user-chosen file; they are excluded from the plugin ZIP and public source. Source/version/bounds/date/checksum and attribution accompany the cache; exported rasters retain attribution in the project layer. No key is required; availability is not guaranteed.

See [Dresel service, OSM attribution and privacy](docs/DRESEL_OSM.md). One in-flight Overpass request is allowed per GeoLichen process; no host rotation circumvents a refusal. Normal access needs no key or prior permission; the operator asks for advance contact for large-scale use. No availability guarantee is offered.

## MIT scope and QGIS distribution

The MIT grant covers the original GeoLichen code and does not change QGIS/PyQt or other third-party licenses. QGIS/PyQt dependencies are not bundled. Distributors of a combined work must comply with the applicable GPL and other dependency requirements, retain the MIT notice and preserve external-data attributions. The QGIS repository requires GPLv2-or-later compatibility; MIT/Expat is GPL-compatible. This does not constitute a guarantee of repository approval.

- https://plugins.qgis.org/docs/publish
- https://www.gnu.org/licenses/license-list.html#Expat
- https://opensource.org/license/mit

Previously distributed GPL releases retain their original terms. Version 15.6.41 adds the author's MIT grant for the original code.


## Toponimi dell’Alto Adige

`resources/toponimi_alto_adige.json` contiene i riferimenti con denominazione italiana del dataset cartografico toponomastico della Provincia autonoma di Bolzano. GeoLichen conserva i nomi alternativi, converte le coordinate in WGS84 e usa i punti come riferimenti documentari. [Dataset cartografico toponomastico](https://natura-territorio.provincia.bz.it/it/dataset-toponomastico-cartografico-provinciale) · [Condizioni CC0](https://natura-territorio.provincia.bz.it/it/download-e-webgis). Le varianti documentate di Vallelunga, Melago e Passo di Resia derivano da fonti territoriali. [Vallelunga e Melago](https://www.suedtirol.info/en/en/experiences-and-events/plp-experiences/experiences-south-tyrol/pdp-experience.smgpoi227061a349dc3189333c8ee6873d672d.langtauferer-panoramic-trail.s-valentino--st--valentin) · [Passo Resia](https://www.suedtirol.info/en/en/information/mobility/traffic-restrictions/reschenpass-passo-resia).

## Carta fitoclimatica d’Italia

Lo ZIP include `resources/fitoclima_mase.gpkg`, una copia della Carta fitoclimatica d’Italia del Geoportale Nazionale MASE, convertita in GeoPackage e salvata come `fitoclima_mase`. Proprietario MASE, autore CNR – Istituto di ecologia e idrologia forestale, scala 1:250.000. La carta è distribuita con licenza CC BY 4.0. [Metadati RNDT](https://geodati.gov.it/geoportale/visualizzazione-metadati/scheda-metadati?metadataid=m_amte:299FN3:2b8ed8fd-6ae1-4594-cd25-405c36569685) · [Testo della licenza](https://creativecommons.org/licenses/by/4.0/).

La Carta litologica d’Italia ISPRA, scala 1:100.000, è scaricata dal servizio SINAnet e convertita in GeoPackage. Il campo `descrizione` riproduce `litologia` per GeoLichen. Licenza CC BY 4.0. [Metadati RNDT](https://geodati.gov.it/geoportale/visualizzazione-metadati/scheda-metadati?metadataid=ispra_rm:Meta_Geo_SV000004_SVD).
