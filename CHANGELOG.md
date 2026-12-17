# 15.6.79

- I buffer automatici usano raggi e limiti documentati per ogni tipo di località. Per le aree estese, il rettangolo del geocoder può ampliare il cerchio sul punto scelto. L’analisi registra il raggio usato e segnala quando raggiunge il limite iniziale.

# 15.6.78

- Quando la coda è vuota, GeoLichen indica se si possono riprovare ricerche precedenti o scegliere una riga anteriore.
- La sequenza conta tutte le righe dell’intervallo scelto e indica quali elaborerà e quali richiedono una verifica manuale. L’opzione di ripetizione include anche i campioni senza esito o senza candidati ecologici.
- Dopo una pausa, la modalità «Solo le righe selezionate» riprende dalla selezione iniziale.

# 15.6.77

- L’analisi in sequenza parte dalla riga selezionata e procede nell’ordine dei campioni. Puoi scegliere anche le sole righe selezionate o tutta la tabella.
- **Stop sequenza** è disponibile anche durante il passaggio al manuale e interrompe il calcolo dell’incertezza del campione corrente.

# 15.6.76

- Dopo **Passa al manuale**, la sequenza calcola il rank 1 nell’area disegnata e prosegue al salvataggio. La conferma manuale di un punto salvato consente di riprendere la stessa sequenza.

# 15.6.75

- I cartellini dell’Alto Adige mostrano i nomi italiani quando è disponibile una corrispondenza nel repertorio provinciale o una variante documentata. I riferimenti si possono cercare anche nei GeoPackage già preparati.
- Il repertorio provinciale fornisce riferimenti cartografici utilizzabili senza rete. Le descrizioni relative, come «a est di Melago», richiedono la verifica della località prima di scrivere un punto.

# 15.6.74

- La chiusura delle finestre di download al termine dell’acquisizione lascia proseguire la sequenza e ripristina i comandi del pannello.
- **Passa al manuale** mette in pausa la sequenza e apre gli strumenti di punto e linea per il campione selezionato.

# 15.6.73

- Nella verifica delle località, **Annulla sequenza** ferma la coda sul campione corrente. **Salta campione** lascia la riga da verificare e passa alla successiva.

# 15.6.72

- Il comando **Punto più probabile · Analisi in sequenza** si apre anche prima della prima analisi singola.

# 15.6.71

- **Punto più probabile · Analisi in sequenza** è disponibile nella sezione Analisi ecologica. Può elaborare le righe selezionate, riprovare le località già esaminate e mostrare il punto e l’incertezza per cinque secondi prima di salvare il risultato.
- La ricerca nei cartellini di erbario usa indicazioni di provincia o regione, toponimi alternativi e gli estremi dei sentieri scritti in italiano, tedesco e latino. La coda richiede una corrispondenza geografica univoca oppure una scelta registrata nell’archivio.

# 15.6.70

- La preparazione dei campioni segue le intestazioni e l’ordine del modello di erbario. La tabella mostra località, area, substrato, roccia, forofita, quota e note in colonne dedicate.
- La tabella mantiene le trascrizioni originali e gli esiti di verifica. Le analisi in sequenza continuano a leggere anche i GeoPackage preparati dalle versioni precedenti.

# 15.6.69

- Read mixed specimen text from any source column. Separate locality, municipality, elevation, substrate, habitat, explicit identification and original coordinates, with per-field source tracking.
- Distinguish metric elevation from offsets along or relative to a place, and flag conflicting evidence while keeping original values.
- Show a labelled table preview of the extracted fields.

# 15.6.68

- Validate specimen field assignments before preparing the table. Reject duplicate assignments and structured herbarium columns mapped to incompatible roles. Add a button to restore the suggested assignments.

# 15.6.67

- Recognize structured herbarium transcriptions and normalize selected German, English and Latin ecological expressions offline. Keep the original transcribed fields and taxonomic revisions.
- Extract locality search hints without replacing the full locality. Distinguish slope exposure from geographic directions.
- Normalize metric elevation ranges and preserve label coordinates separately from ecological outputs. Refer reported coordinates and ambiguous readings for review before batch analysis.

# 15.6.66

- Preserve explicit deadwood as a substrate detail. Optional survey polygons provide evidence of deadwood at a candidate, while forest cover remains indirect.
- Prepare an Excel, CSV or QGIS table as a working GeoPackage with mapped fields, original labels and import review flags.
- Process the working table sequentially with pause, stop and resumable row-level results. Refer ambiguous locations for review and use cached or confirmed localities with public Photon.
- Keep download status messages in the dock while online datasets are being prepared.

# 15.6.65

- Choose whether to prepare OSM trails with each buffer or reuse trails downloaded for a study area. Show the selected mode and coverage next to the buffer and allow retrying a failed buffer download.

# 15.6.64

- Use actual TINItaly raster bounds for cropped official tiles such as the Trieste tile. Check that the real tile footprints cover the buffer before assembling a mosaic.

# 15.6.63

- Prepare the national offline maps from one button in the online data panel. Bundle the public MASE/CNR phytoclimate snapshot and download ISPRA lithology on first use. Associate both layers and make the national GeoPackage reusable between projects.
- Let records with a blank taxon use their label data without making an ITALIC request.

# 15.6.62

- Reuse downloaded MASE geolithology and fitoclimate offline between QGIS sessions. Provide controls to open local copies and opt out of network requests for the two maps.
- Recognize failures of the MASE cartographic database in WFS error documents.

# 15.6.61

- Record the geology layer and field used at the candidate. Distinguish observed geology, direct lithology scoring, soil pH measurements, and pH inferred from lithology.
- Show which geology source was used in QGIS, including local overrides and online areas that do not cover the analysis buffer.

# 15.6.60

- Download the national MASE geolithology map for the chosen area of interest and use its `descrizione` field automatically for ecological analysis. A geology layer explicitly configured by the user retains priority.

# 15.6.59

- Evaluate forest distance for bark, wood and deadwood records, with a weaker habitat contribution for a mixed ITALIC substrate list containing a woody option when the specimen label does not resolve the substrate.
- Document test downloads of the national lithological and ecopedological maps and the fields found in each.

# 15.6.58

- Break down initial-grid timings by DEM, vector layer queries, forest and trail distances, ecological scoring, and GSS.

# 15.6.57

- Show ecological analysis timings for grid setup, trail indexing, sampling and scoring, refinement, ranking, uncertainty, and output layers.
- Reuse the trail index across refinement passes of the same analysis.

# 15.6.56

- Use the official fitoclimatic map as the vegetation-belt source and export its thermotype and ITALIC comparison in the candidate grid.
- Open a saved fitoclimatic GeoPackage directly and use the same fields as the downloaded layer.

# 15.6.55

- Define locality search and online data preparation independently with a drawn rectangle or a project polygon layer.
- Use only prepared OSM trails in the ecological distance calculation and report download failures with a copyable, printable dialog.
- Split large Dresel downloads into four sequential queries and publish only complete results.
- Give selected local environmental layers precedence over prepared and archived data.

# 15.6.54

- Open a local environmental GeoPackage and attach its fitoclimate, geology and soil layers to the active project.
- Keep the chosen environmental archive available during ecological analysis without querying the fitoclimatic WFS.

# 15.6.53

- Compare the candidate’s fitoclimatic thermotype with the species’ ITALIC altitudinal classes. Show the indicative match and source ranges in the preview, grid and report.

# 15.6.52

- Display the fitoclimate macroclimate and its matching thermotype in the candidate preview, grid and report.
- Identify cartographic database connection errors returned by the MASE endpoint without exposing internal service details.

# 15.6.51

- Start locality search from the guided ecological analysis when the selected record needs a search area. Reuse an existing area for the same record, including manual buffers.
- Display the specimen substrate and the candidate’s GIS substrate separately in the environmental report, including PDF exports.

# 15.6.50

- Prepare trails and fitoclimate on the common area. Send the entire selected trail area to the provider without a client area threshold and retain the existing request timing and backoff.
- Acquire official INGV TINItaly tiles when creating a geocoded or manual buffer. Store the complete native GeoTIFFs persistently and reuse them for later buffers, including at tile boundaries.
- Sample the prepared fitoclimate memory layer directly. Keep the descriptive classification separate from the local vegetation belts.

# 15.6.49

- Let either ecological analysis action close an unconfirmed candidate and restart. Restore the controller state when candidate confirmation ends, including early closure.
- Add a persistent Dresel trail download switch under Accessibility, synchronized with the area controls. Reuse matching prepared trails without a second request.
- Report forest polygons as land cover and leave the GIS substrate unavailable when no gridded observation establishes it.

# 15.6.48

- Recognize lithology names, abbreviated labels, bryophytes, named host trees and other recorded supports. Consider explicit support phrases in mapped specimen notes and recognize common missing-value markers.
- Preserve the original value and distinguish ambiguous or negated observations from missing data. Recognized supports without a dedicated environmental layer use the existing generic score and report their group.

# 15.6.47

- Show download status and analysis source controls together for the selected area. Keep local layer selection, field mapping and raster priority in an expandable section.
- Preserve the local vegetation belt and its field when preparing the separate fitoclimatic context. Keep area DEM selection separate from local rasters.
- Use the same specimen-label interpretation in manual and automatic ecological analysis. Recover the label, its provenance and the selected ecological pipeline when environmental inputs invalidate the prepared profile.
- Use ITALIC as the substrate source only when the specimen label provides none. Preserve unclassifiable label values and distinguish taxon inference from an observed substrate in reports.

# 15.6.46

- Continue ecological analysis when prepared OSM trails are missing or outside the active area. Use selected local accessibility layers when available and show a non-blocking notice.

# 15.6.45

- Require an explicitly drawn shared AOI before online layer acquisition. Add central source selection and one preparation action; associate temporary DEM, trails and fitoclimatic layers with their corresponding controls.
- Reuse prepared AOI datasets during buffer/manual corridor/centroid analyses without per-record downloads. Reject missing, stale-session or out-of-area data. Retain valid local inputs and previously conserved files.
- Materialize vector layers in memory and copy numeric DEMs into a project-owned temporary workspace. Plugin reload must not delete active files; clearing the project or exiting cleans the workspace. Saved projects require re-preparation of session data or explicit data export.
- Distinguish network/QGIS OperationCanceled errors from user cancellation and deadlines; report elapsed/network limits and preserve backoff. Keep the UI event loop responsive while only Overpass HTTP/JSON work runs in a worker; geometry/layer work remains on the main thread. Retain TLS/proxy configuration and selected-host limits.
- Live diagnosis found tiny GET/POST queries timing out outside QGIS too; direct status and empty-query requests also timed out. No remote-service recovery or confirmed quota exhaustion is claimed. Full cached coverage and local layers remain alternatives.
- Update manuals for the common AOI workflow, temporary lifetimes, partial failures and manual exports. Scores and uncertainty formulas are unchanged.

# 15.6.44

- Merge local vegetation layer/field selection and online fitoclimatic source controls into one group. Keep existing project bindings, mode keys and the distinct ecological meanings of local belts and d_macrocl1.
- Add a cache cleanup button and reviewed preview. Clear known Photon, OSM and ITALIC responses by default; automatic DEM/vector files require a separate opt-in.
- Protect all current project sources (including hidden layers and VRT raster dependencies), manually saved dataset paths and paired cache sidecars. Preserve confirmed locality archives, ITALIC indices/snapshots, settings, working datasets and server backoff.
- Restrict cleanup to named per-profile cache files, reject symlinks/junctions and arbitrary paths, rescan current protections, skip new/changed files, report errors, and cancel cleanup on plugin unload or active downloads.
- Update user instructions; ecological scores, ranking, uncertainty formulas and scientific field mappings remain unchanged. No cache is cleared by installing this version.

# 15.6.43

- Add opt-in PCN fitoclimatic WFS polygon acquisition using the working case-sensitive /WFS/ map path and the exact d_macrocl1 attribute. Preserve associated source fields and source/licence provenance.
- Support automatic +10% buffer extents, manual GeoJSON areas, current-record/geometry guards, cancellation, bounded downloads and complete persistent coverage reuse. Compare WFS hits with received feature counts; reject truncated, invalid or provider-error responses without disclosing database details.
- Include fitoclimatic context in candidate previews and the fitoclima grid attribute, separately from local vegetation belts. Do not invent altitude conversions or change ecological weights, ranking or uncertainty formulas.
- Share bounded QGIS streaming transport with TINItaly while preserving TLS/proxy configuration. The legacy PCN service forces HTTPS to HTTP; use its documented public HTTP endpoint explicitly and explain this limitation.
- Keep downloaded polygons hidden on the map by default, retain manual/local environmental choices, and update user documentation and attribution. Dataset files remain outside releases and Git.

# 15.6.42

- Prepare automatic/manual TINItaly coverage immediately for accepted manual point buffers, moved/resized buffers and line corridors, before environmental/ITALIC evaluation.
- Query the new full manual geometry with the existing DEM margin, cache, cancellation and source-record guards; keep local-only mode free of DEM downloads.
- Preserve the manual area and show a retry status after DEM failure/cancellation. Stop corridor candidate calculation and avoid an immediate second download; do not overwrite failure status on buffer redefinition.
- Preserve scoring formulas, user DEM priority, hidden raster footprints and MIT license. No remote environmental-layer acquisition is introduced.

# 15.6.41

- Publish the author's original GeoLichen source under the MIT License, copyright 2026 Luca Grazia.
- Align LICENSE, SPDX, package metadata, README, third-party notices and user documentation. Previously distributed GPL releases retain their terms. Third-party dependencies and datasets are not relicensed.
- Preserve DEM visibility behavior, scoring, downloads and all runtime functionality.

# 15.6.40

- Add an explicit GeoLichen program copyright notice for Luca Grazia (2026), retaining GPL-2.0-or-later and the unaltered GPL text/FSF license-document copyright. External data attributions remain separate.
- Hide plugin-managed TINItaly raster footprints immediately when registered or restored from a project; retain files, layer references, selected DEMs and numeric sampling. Successful point confirmation also hides a managed DEM if it was manually shown during review. User-owned local raster visibility is preserved.
- No automatic PCN environmental-layer acquisition or ecological field conversion is introduced in this release.

# 15.6.39

- Use Dresel Overpass with an explicit regional selector (Europe by default); do not silently rotate to other public hosts after failures or refusals.
- Serialize GeoLichen Overpass requests, retain bounded POST requests, app identification, cache and progressive Retry-After-aware pauses.
- Separate cache namespaces by provider/region; retain complete pre-Dresel global archives, acquisition dates and truthful provenance. Empty regional responses explicitly warn about coverage.
- Add OSM contributor/ODbL attribution, layer metadata, service/data timestamps and source/terms links. Regional coverage, current-data limits and provider privacy are documented.
- Hide only plugin-managed TINItaly rasters after successful point writes (guided, automatic, centroid and copy), preserving the raster files, project layer and DEM sampling. Cancelled or failed writes leave raster visibility unchanged.

# 15.6.38

- Photon endpoint remains configurable under collapsed advanced settings.
- Add optional TINItaly 1.1 numeric WCS acquisition at native 10 m / EPSG:32632.
- Automatic downloads extend full buffer width/height by 10% plus native-cell terrain margin; complete coverage is verified before reuse.
- Manual rectangle selection saves a persistent GeoTIFF at a chosen location.
- Preserve user-selected local DEM priority, cancellation and source-record checks; no changes to score formulas.

# Changelog

## 15.6.37 - Environmental field dictionary and distinct rank-1 marker

- Display rank 1 as a larger gold star with a dark outline and a light halo, drawn above other candidates. Preserve ranking, coordinates, selection and uncertainties.
- Match Italian/English names and QGIS aliases separately for geology, soil reaction/pH, forest/tree types and vegetation belts. Check field types and at most 24 attribute rows without geometries; cache schema suggestions to avoid repeated scans during layer refresh.
- Select a single clear field automatically, show proposed alternatives for ambiguous fields and require explicit selection before using them in analyses. Reject numeric IDs as automatic pH evidence and keep pH methods distinct.
- Persist selected layer IDs and per-layer field mappings in the QGIS project, prioritize manual mappings over new suggestions and legacy dock state, and warn if a saved field disappears. Keep identically named layers separate. No source-table attributes are created or changed by inference.
- Honor confirmed geology and soil fields in downstream environmental evaluation instead of silently substituting GRUPPO_LITO or a different pH method. Legacy direct service calls keep their existing fallback when no confirmed mapping exists. Ecological score formulas, grid and uncertainty formulas are unchanged; corrected input selection can change results.

## 15.6.36 - Optional OSM trail download-time notice

- Show a wrapped, non-modal banner under the OpenStreetMap trails option in Accessibility. Explain possible extra analysis time, server availability, reusable archives and the local-layer alternative. Hide it when OSM is disabled; keep it synchronized when session settings are restored.
- Preserve source mappings, ecological calculations, uncertainty, network backoff and archive rules. Automatic environmental field-dictionary enhancements are a proposal, not implemented in this release.

## 15.6.35 - Shared Overpass backoff and proven archive coverage

- Share non-blocking per-endpoint backoff after HTTP 502/503/504 and network deadlines: 60, 120, 240, 480, then 900 seconds across areas and both Overpass clients. Honor longer Retry-After values and existing 406/429 refusal behavior. Successful complete responses reset the busy history; no automatic retry loop or extra endpoint is added.
- Store atomic coverage sidecars binding the original query bounds, highway selection, endpoint, acquisition time and SHA-256 of complete trail responses. Reuse a fresh archive only if it covers the entire requested box; recover archives up to 30 days after online failure, with age and warnings. Always clip to the current buffer and preserve original data timestamps.
- Keep legacy exact-query caches usable; establish coverage only when their exact query is known. Reject unknown coverage, partial responses, mismatched hashes, unsupported provenance, incomplete areas and expired data.
- Document local REL/Geofabrik alternatives and current evidence. Preserve ecological formulas, grid, uncertainty, TLS, original datasets and installed cache content.

## 15.6.34 - Offline security checks and current release documentation

- Run Bandit and detect-secrets offline on the allowlisted release/public source; report low findings without suppression and block medium/high findings, unresolved potential secrets or incomplete scans. Add the check to GitHub CI and release preparation using a separate developer Python.
- Restrict the optional ITALIC index builder to the official HTTPS API, including redirects. Explicitly label the synthetic BasicAuth redaction fixture; no real credential was found.
- Align compatibility metadata to QGIS 3.40–4.2 and distinguish passed Linux/macOS checks from pending Windows and interactive QGIS 4 acceptance. Update manual, publishing and development instructions; retain historical notes as history.
- Leave ecological formulas, uncertainty, altitude filters and the normal locality/trail workflow unchanged. No dataset or cache is redistributed.

## 15.6.33 - Overpass outage recovery and phase timings

- Preserve the 24-hour fresh trail cache. After download failure, recover only an identical-query, complete archive no older than 30 days; label its age and failure, clip it again to the current buffer and preserve its original modification time.
- Suppress repeated failed requests for the identical cache key for 60 seconds across service instances; preserve fresh-cache precedence, existing refusal handling and retry after expiry. No server bypass or extra endpoint is added.
- Record separate download_sentieri_osm and calcolo_ecologico phase timings, including failed runs, in the existing performance dialog. Propagate archive warnings into the ecological result notice.
- Leave scoring, uncertainty and altitude filters unchanged. New downloads still depend on Overpass availability; no partial response becomes a trail dataset.

## 15.6.32 - First public CI compatibility corrections

- Activate source-only GitHub CI after synchronizing the public repository.
- Replace integer text format in the candidate dialog with Qt.TextFormat.RichText; Qt 6 rejected the integer and prevented candidate confirmation.
- Correct the indexed-snap regression: QgsSpatialIndex may return more than eight IDs when neighbors tie. Assert the actual shortlist is measured and still excludes the full grid, preserving production selection behavior.
- Preserve scoring, uncertainty, request policies and all datasets.

## 15.6.31 - Verified development and distribution workflow

- Preserve the 15.6.30 baseline in local commit ba40402.
- Add a cross-platform QGIS suite runner, fail-closed release preparation, source checks, focused Ruff checks and optional pre-commit hooks.
- Prepare read-only GitHub Actions checks for pinned official QGIS 3.40 and 4.2 images; package only after successful checks. No automatic publication.
- Centralize sanitized QGIS diagnostics and expose an opt-in detail setting in the performance dialog. Preserve TLS validation, service failure behavior, ecological formulas and candidate workflows.
- Update the user manual for Photon/OSM, circular buffers, current uncertainty labels, previews and cache/error behavior. Document actual compatibility evidence separately from pending acceptance tests.

## 15.6.30 - Slow geocoder responses and offline cache recovery

- Increase Photon request waiting from 12 to 35 seconds, with a shared 80-second network budget per initial/deeper search and the existing six-request cap/rate spacing. Reject an expired budget before rate waiting.
- If a municipality request fails, check valid cached locality variants without new network attempts. Preserve endpoint, bbox, proximity and TTL cache isolation; label cache results and retain the online error instead of presenting it as a missing place.
- Keep name ranking/filtering, circular buffers and ecological scoring unchanged. Update the status before lookup to explain bounded waiting.

## 15.6.29 - Candidate preview and empty-analysis alerts

- Show WGS84 latitude/longitude and the selected candidate’s GeoLichen R55-S65 model radius below the ecological action buttons. Debounce model calculation by 150 ms and cache up to 32 candidates per result; do not run ecological ranking or full GBIF/MCI/SSI analysis on mouse movement.
- Clear pending previews on capture cancellation, invalidation and stale source selection. Preserve existing uncertainty formulas and verify model radius against candidate confirmation.
- Explain zero compatible candidates with actionable locality/buffer/altitude/DEM/environment checks, retain original filter diagnostics, reject empty service results and invalidate previous results after analysis failure to prevent stale confirmation.
- Document a measured lossless data-packaging study and the choice of whole-Lombardy coverage, including incomplete local DEM coverage and the need for a portable project/configuration preset. No dataset is included in the plugin ZIP.

## 15.6.28 - Targeted locality exploration

- Continue the initial lookup after partial matches using up to three unique search-only variants per reference: original/expanded name, simplified connectors and a complete municipality suffix removed. Keep the original record text and semantic interpretation intact; share repeated work across parser and record queries. Exact-name hits retain the short path.
- Prioritize full own-name and distinctive-token coverage before context scores. Compare the municipality with structured source city/municipality fields, not a substring in the locality name; explain conflicts without excluding border alternatives.
- Add a search inside the map extent captured before candidate previews. Transform the project CRS to WGS84, intersect with configured search bounds, keep this action strictly bounded and preserve old choices on empty/error responses. The action neither changes project search settings nor creates a buffer.
- Retain cache, serialized requests, six-request cap, archive review, circular buffers and ecological scoring. Partial matches remain unverified and unmarked as recommendations.

## 15.6.27 - Distinguish locality names from municipality context

- Apply own-name plausibility checks to generic localities too. A known municipality token alone cannot justify a distinct locality match (for example, Foppe di Braone must not recommend Municipio di Braone).
- Warn explicitly when only partial names are available, both initially and after deeper lookup. Preserve explicitly confirmed historical aliases.
- If only the municipality was found for a distinct locality, open the retry/manual path with no municipality candidate substituted silently. Town-only lookups remain supported.
- Preserve circular buffers, ecological formulas and bounded network usage.

## 15.6.26 - Stronger locality search and confirmed anchors

- Add an editable name and bounded "Cerca altre località" action in the locality selector, including empty initial results. Explore variants beyond first success, merge by OSM identity and retain previous candidates on network failure.
- Share conservative abbreviation/accent/apostrophe normalization across geocoding and semantic parsers, preserving original record text. Filter unrelated fuzzy natural-feature hits while tolerating spelling variants.
- Use OSM tags for type-aware ranking and readable types; explain source, query variants, municipal evidence and saved confirmations. Keep distant alternatives available and rerank against the current edited query.
- Add optional project polygon/name-field controls for municipal boundaries. Check actual geometry, holes and borders, use metric boundary distances and load geometries only for matched municipalities. Fall back to explicitly labelled town-center proximity without a polygon.
- Add a persistent per-profile archive of explicitly confirmed locality anchors, scoped by name and municipality and checked against the search area. Reuse offline with explicit review, inspect/remove entries, disable use/saving, write atomically and preserve unreadable archives. Ecological outputs are excluded; moved source anchors remain separate choices.
- Preserve circular operational buffers, ecological scoring and manual capture workflows. Add local regression, controller integration and real Qt6 dialog coverage.

## 15.6.25 - Circular locality search and Overpass waiting

- Always use a metric circle on the selected geocoder point for every searched locality, rather than an OSM polygon or expanded provider rectangle. Retain centralized type-specific point radii and existing explicit-accuracy adjustments.
- Recognize `laghetto`/`laghetti` as lakes, using their 300 m base radius. Skip the unused Overpass locality-geometry lookup. Preserve independent documentary geometry and uncertainty formulas; changed search candidates may change ecological results.
- Separate the trail query execution budget (25 s) from network waiting (60 s per endpoint, at most two endpoints), allowing queuing/transfer beyond the previous 27 s total cutoff. Keep bounded cancellation, refusal cooldowns, existing endpoints and the same trail query/cache keys.
- Check underlying QGIS reply errors even when the blocking call returns NoError; keep the inactivity abort just after the total watchdog to prevent competing timeout diagnostics.
- Add circle/center/documentary-separation across locality types, network-budget and delayed-response regressions. Public server availability remains external to the plugin.

## 15.6.24 - Distinguish OSM paths, tracks and access roads

- Categorize the downloaded layer by its original OSM highway tag: walking/equestrian paths in purple, tracks in brown, access roads in grey; show only present categories in the legend.
- Show persistent counts of clipped segments by group, including an explicit notice if only roads/tracks were returned; keep network errors visible during candidate selection and clear the summary on buffer changes.
- Enforce a total QGIS POST deadline in addition to inactivity timeout. Report busy HTTP 502/503/504 responses clearly; preserve refusal cooldowns and existing endpoints.
- Reject malformed/partial cached Overpass payloads while retaining valid cache and exact-buffer clipping.
- Verify exact-name single-candidate Photon behavior and existing local path data; document unresolved public-server availability. No geocoder expansion, score or uncertainty formula changes.

## 15.6.23 - Independent evidence and exact analysis optimizations

- Use the current locality context and canonical summit aliases; reserve locality coherence for Geography and route proximity for Accessibility, preserving the four 25% macro weights.
- Preserve low measured Accessibility values instead of accidentally clipping them to the missing-data neutral value of 50.
- Make altitude compatibility gradual for single elevations and consistent for intervals; keep existing hard tolerances and avoid midpoint preference. Do not assign south-facing aspect to flat DEM cells.
- Treat zero distances as real measurements. Replace legacy tie breakers with explicit elevation/locality/trail/center/id ordering.
- Keep soil chemistry separate from observed ground support; distinguish uncertain forest-host proxies from specific host incompatibility.
- Reuse WGS84 distance measurement, share DEM neighbours, skip expensive sampling for altitude-rejected points, reuse record invariants and transformed forest geometries, aggregate official environment once and calculate uncertainty only on the final refined grid.
- Add an exact compact-cluster SSI shortcut with full-algorithm equivalence checks, not an approximate or changed stability index.
- Align candidate labels and new field aliases with the existing R55-S65 method while preserving legacy S70 column recognition. Fix the empty-candidate uncertainty fallback.
- Add synthetic regressions, a reproducible local benchmark and documentation of model changes, measured performance and validation limits.

## 15.6.22 - Restore locality review before buffer creation

- Always show the locality-selection dialog for a successful geocoder result, including when only one candidate is returned.
- Label the confirmation action "Crea buffer" and explain single/multiple-result review; preserve double-click confirmation and cancellation.
- Preview each selected locality on the map, then clear the preview on acceptance, cancellation or errors.
- Build the buffer only from an explicitly selected candidate; abort if an accepted dialog supplies no valid selection.
- Retain automatic ecological analysis after locality selection and all existing ecological formulas and trail behavior.

## 15.6.21 - OSM trails inside the current buffer

- Clip downloaded line geometries to the exact search buffer rather than using every way returned for its bounding rectangle; support polygon holes, separate fragments and manual corridors.
- Keep OSM IDs and trail attributes on clipped fragments. Reject corrupt coordinate sequences without joining across missing segments.
- Reclip cached raw responses to each current geometry, including different buffer shapes sharing an envelope.
- Remove managed temporary OSM trails when the record/buffer changes, and before a new download; preserve user-supplied line layers. Do not reuse a checked old OSM layer after disabling downloads or after a download failure.
- Add circle, hole, cache-shape, corridor and stale-layer regressions. Live Overpass availability is still unverified; timeouts remain distinct from an empty successful result.

## 15.6.20 - OSM locality search

- Replace MapTiler geocoding with Photon/OpenStreetMap, without an API key; expose the Photon URL in configuration and retain search-area controls.
- Wire the optional wider search after an empty area-constrained response; mark expanded candidates for review.
- Cache lookups for 30 days, serialize/throttle requests and cap network variants at six per interactive lookup; stop on network failures and preserve manual workflows.
- Prefer bare toponyms and exclude roads/railways when searching natural passes/peaks/valleys, avoiding roads named after a pass.
- Preserve the existing Overpass geometry/trail workflow and ecological score formulas. Identify requests, preserve application identification after QGIS rewrites headers, update the fallback endpoint and share handling of refusals, cooldowns and incomplete responses.
- Limit accessibility selection to usable vector line layers; fix checked-state comparison for Qt 6. Retain OSM failure notices after ranking and remove outdated trail layers.
- Add local integration/regression coverage and document the difference between verified Photon live search and unresolved Overpass live availability.

## 15.6.19 - QGIS 4 / Qt 6 compatibility

- Retain QGIS 3.22+ while allowing the experimental package on QGIS 4.x.
- Use scoped Qt enums, `exec()` and the correct QAction module for each Qt generation.
- Use QMetaType field types on QGIS 3.38+, with QVariant fallback on older releases.
- Prefer current QGIS enums and explicitly decode Python enum values for geometry and network errors.
- Add real-PyQt6 widget/API checks and instructions for the remaining full QGIS 4 acceptance test.
- Preserve ecological weights, formulas, ranking and data formats.


## 15.6.18

- Restore "Suitability Surface" in the visualization menu and explain in its hover descriptions that it displays an ecological-suitability heatmap.
- Preserve the heatmap selection when updating from 15.6.17.

## 15.6.17

- Rename the visualization option from "Suitability Surface" to "Heatmap", preserving its rendering and the selected mode across updates.

## 15.6.16

- Add concise Italian hover descriptions to main-panel buttons, disclosure headers, dialog actions, exports and diagnostic tools.
- Explain the difference between opening the next step, saving data, retrying and cancelling; use native Qt tooltips that disappear automatically.

## 15.6.15

- Keep long layer and field names from forcing horizontal scrolling in the dock; show complete selected names in tooltips.
- Let form fields move beneath labels when needed, keep diagnostic text wrapped and allow the configuration header to shrink with the panel.
- Verify collapsed and expanded sections at 420, 520 and 800 pixels with long names, scientific names and URLs, without hiding the horizontal scrollbar.

## 15.6.14

- Display the full configuration title on a single line.
- Rename guided and automatic ecological actions to "Analisi ecologica step by step" and "Analisi ecologica automatica".
- Place both actions side by side in one ecological-analysis box, with full-width record copying below; preserve controller bindings and analysis behavior.

## 15.6.13

- Keep retry and use adjacent on the right of the candidate prompt, with exit on the left, independent of native dialog button ordering.
- Expand the configuration disclosure header to the full plugin-panel width.
- Place locality search and centroid completion in a single 4:1 row; replace the centroid text with the user-supplied target/add icon, retaining its tooltip, accessible name and existing behavior.
- Include only the explicitly allowlisted PNG interface asset in release packages; keep datasets and compiled binaries excluded.

## 15.6.12

- Guide manual ecological placement directly from the analysis button: ready-grid prompt, map picking, rank preview with use/retry/exit, then the existing candidate editor.
- Remove the separate ecological confirmation button and the duplicate final confirmation after the candidate editor; its acceptance saves through the existing writer.
- Reuse the ranked grid on retry and build a local metric spatial index for snapping; show pickable candidates alongside heatmaps when needed.
- Restore the previous map tool on exit/Escape/right-click; disconnect capture on tool changes, invalidation and plugin unload. Stop stale-record/result confirmations and keep automatic rank-one processing separate.
- Preserve the 15.6.11 scoring, grid policy, heatmap calculations and uncertainty methods.

## 15.6.11

- Keep missing pH, slope and tree observations distinct from evaluated compatibility; use fixed neutral missing weights for every ecological group.
- Pass structured substrate, lithology and habitat evidence from the ecological engine to the official scoring model instead of parsing diagnostic text.
- Remove generic tree bonuses for ground/rock/moss records and soil-pH scoring on rock/bark; compare soil reaction with the species preference.
- Downweight forest context proxies, preserve isolated-tree/deadwood possibilities and avoid confirming habitat from missing substrate, slope or a universal altitude threshold.
- Export environmental evidence coverage, quality-adjusted coverage and the neutral contribution; update MCI completeness to use observations instead of preferences.
- Keep the four macro weights at 25% each and retain existing locality, altitude-filter, heatmap and confirmation workflows. Scientific accuracy and weight calibration still require independent benchmark records.

## 15.6.10

- Enclose manual ecological analysis, automatic processing and copying in one ecological-analysis box, retaining a separate inner frame around manual analysis and confirmation.

## 15.6.9

- Separate locality georeferencing and ecological analysis into sibling boxes, with automatic processing and copying below both sections.

## 15.6.8

- Rename the main actions to "Ricerca della località", "Copia su altri record" and "Analisi ecologica del punto più probabile".
- Group ecological analysis and point confirmation in one box; keep automatic processing and copying below it.

## 15.6.7

- Add "Punto più probabile automatico" below the existing ecological search button.
- Resolve the locality using the existing chooser, rank the grid, then write rank 1 coordinates, DEM elevation and uncertainties directly to the selected row.
- Reuse the manual confirmation calculations, create missing output columns automatically and show the saved point even in heatmap-only mode.
- Stop on locality cancellation, analysis failure or source-selection changes; preserve pending table edits and prevent overlapping automatic runs.

## 15.6.6

- Label point-confirmation uncertainties as "Incertezza località" and "Incertezza GeoLichen", preserving GBIF and R55–S70 calculations and existing columns.
- Add a button to create missing numeric confirmation columns, with short portable names and without committing unrelated pending edits.
- Copy confirmed points to explicitly chosen rows using a separate multi-selection dialog with locality/municipality and text filters.
- Exclude hidden rows, confirm destination counts and reject destinations changed after preview; roll back source-row edits together on write failure.
- Fix ambiguous coordinate-field detection and transform copied X/Y values to the destination CRS.

## 15.6.5

- Resample heatmap colors when zooming in or out, including existing GeoLichen heatmaps.
- Keep source raster values, analysis grid, ecological scores, candidate ranking and uncertainty unchanged.

## 15.6.4

- Follow selection events from all record tables, including detached attribute windows, instead of prioritizing a cached unselected source.
- Show the source table selector with layer IDs so duplicate names remain distinguishable.
- Restore mappings independently per source and keep source-selection observers correct across reloads and layer removal.
- Reject ranking and confirmation when results belong to another source/row, including a selection change while confirmation is open.
- Cancel pending manual capture when the source record changes and report the exact table/selection count in selection errors.
- Retain API key, layer choices, DEM priority and manual settings in process memory during plugin reloads.

## 15.6.3

- Keep the computed R55–S70 radius visible above its destination field, even with candidate details collapsed.
- Display unavailable model radius explicitly and verify numeric output to the source table and confirmed-points layer.

## 15.6.2

- Keep listening to the configured source table when result layers become active.
- Store input field mapping on the source layer in the QGIS project and restore it after plugin reload.
- Recover a uniquely selected source table and offer field configuration on first analysis.
- Require exactly one current selection; never reuse a stale row or collapse multiple selected rows.

## 15.6.1

- Show current buffer surface area, radius/line offset and base grid spacing.
- Collapse candidate diagnostics while keeping editable values and destination fields visible.

## 15.6.0

- Restore all GeoLichen commands to the Plugins menu.

- Group layer/record configuration, manual geometry tools and ITALIC in collapsible sections.
- Hide legacy result/input summaries and the grid-step input; keep operational status visible.
- Select the base grid step from buffer radius/line offset (10, 30, 50 or 100 m).
- Recompute the grid and discard stale candidates when the search geometry changes.
- Scale and clip the global suitability raster to the new search area and grid step.
- Add centroid completion with WGS84 coordinates, multi-DEM sampling and optional table output,
  without ecological scoring or invented confidence/uncertainty values.
- Extend built-in English lithology and soil terms and automatic field detection.
- Retain adaptive local refinement, manual-line analysis and ecological candidate confirmation.

## 15.5.18

- Prepare English public documentation, dependency/service requirements and
  geographical restrictions, a GPL license text and attribution inventory.
- Use the Vector menu and QGIS networking for ITALIC and MapTiler requests.
- Store ITALIC caches/snapshots inside the QGIS user profile.
- Add package validation and a reproducible ZIP builder; exclude all datasets
  from public source and release archives.
- Limit compatibility metadata to QGIS 3 and mark this release experimental.

## 15.5.17

- Simplify the controller interface, reuse confirmed points and support a
  manually defined line corridor.

Earlier development notes are retained locally in `readme and change/`.
