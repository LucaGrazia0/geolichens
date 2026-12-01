# GeoLichen - Score, indicatori e incertezze

[Torna alla guida rapida](GUIDA_RAPIDA.md)

Questa pagina approfondisce i capitoli 14–15 del manuale completo e le formule della versione 15.6.37. I valori descrivono il modello e i dati disponibili: richiedono validazione con posizioni di raccolta indipendenti.

## 1. Dal confronto al rank

Per ogni candidato GeoLichen confronta le evidenze disponibili con il cartellino e le preferenze riconosciute della specie. I filtri preliminari possono escludere punti incompatibili, per esempio per quota, prima del ranking. I punteggi non recuperano i punti già esclusi.

I candidati rimasti vengono ordinati per GSS. **Rank 1** significa primo nell'analisi corrente, non posizione reale accertata. Il punteggio nella finestra di ricerca della località è distinto dal GSS ecologico.

## 2. GSS: quattro macroscore

Ogni macroscore varia da 0 a 100 e pesa il 25%:

| Macroscore | Che cosa confronta |
| --- | --- |
| Geografia | Coerenza spaziale con località, contesto e toponimo |
| Terreno | Quota, esposizione e pendenza |
| Ambiente | Substrato, litologia, reazione del suolo, habitat e supporto arboreo pertinenti |
| Accessibilità | Distanza dalle geometrie dei percorsi disponibili |

**GSS = 0,25 × Geografia + 0,25 × Terreno + 0,25 × Ambiente + 0,25 × Accessibilità.**

Esempio aritmetico: macroscore 90, 80, 70 e 60 producono GSS 75. Non significa una probabilità di correttezza del 75%.

ITALIC fornisce preferenze e contesto; non è un quinto macroscore. La coerenza con la località entra in Geografia, non viene aggiunta di nuovo all'Accessibilità. La rete di percorsi attuale non prova quale percorso esistesse alla data della raccolta.

### Terreno

I pesi interni sono **20:5:5**: quota 66,67%, esposizione 16,67%, pendenza 16,67%. Sono percentuali del solo macroscore Terreno.

Il confronto altitudinale usa la distanza dalla quota originale o dall'intervallo dichiarato. All'interno di un intervallo la distanza è zero. Con distanza `delta` e tolleranza `t`, lo score altitudinale è `100 − 50 × delta / t`, limitato tra 0 e 100. Se non è specificata una tolleranza valida, questa funzione usa 100 m. Il filtro preliminare per quota è una fase distinta.

Una misura mancante mantiene il proprio peso con contributo neutro, anziché aumentare il peso delle misure presenti.

### Ambiente: microscore e pertinenza

Il gruppo ecologico risolto determina quali confronti sono applicabili.

Per il significato dei campi letti e il collegamento con il profilo della specie, consulta [Layer ambientali e ITALIC](LAYER_E_ITALIC.md).

Le percentuali interne sono:

| Gruppo | Substrato | Litologia | pH | Habitat | Alberi/bosco |
| --- | --- | --- | --- | --- | --- |
| Sassicolo | 37,50 | 37,50 | 0 | 25,00 | 0 |
| Terricolo | 31,58 | 15,79 | 26,32 | 26,32 | 0 |
| Muscicolo | 38,89 | 11,11 | 16,67 | 33,33 | 0 |
| Epifita | 0 | 0 | 0 | 25,00 | 75,00 |
| Lignicolo | 0 | 0 | 0 | 35,00 | 65,00 |
| Sconosciuto | 42,86 | 28,57 | 0 | 28,57 | 0 |

Valori arrotondati; ciascuna riga riguarda il solo Ambiente. Nessun bonus arboreo fisso è attribuito ai gruppi non legnosi.

Il motore distingue requisiti della specie e osservazioni del candidato. La sola preferenza ITALIC non costituisce una misura del territorio. **Habitat** confronta i requisiti riconosciuti con le evidenze pertinenti effettivamente disponibili, per esempio contesto forestale o umidità quando ricavati dal motore. Non è una lettura universale di qualsiasi carta di habitat.

Se `w` è il peso normalizzato del microscore, `q` la qualità dell'evidenza tra 0 e 1 e `s` il suo punteggio, il contributo è:

**Ambiente = 50 + somma di w × q × (s − 50).**

Qui i pesi `w` sommano a 1. Un dato mancante ha qualità zero e resta neutro a 50. I dati presenti non vengono riponderati per occupare il peso mancante. La qualità riduce il contributo di un'informazione indiretta; non è una probabilità scientificamente calibrata. Nella spiegazione del risultato sono disponibili copertura, fonti e componenti mancanti.

Il pH del suolo non misura il pH di corteccia o roccia; un tipo forestale non identifica necessariamente l'albero del campione. Una griglia fitta non aumenta il dettaglio originario di una carta a piccola scala.

## 3. MCI: quanto il punto si distingue dalle alternative

Il **Model Confidence Index** combina sei componenti normalizzate tra 0 e 1:

| Componente | Peso |
| --- | --- |
| Distacco di GSS dal migliore degli altri candidati | 30% |
| Concentrazione spaziale | 20% |
| Completezza delle evidenze | 20% |
| Precisione del tipo di località | 10% |
| Confidenza della classificazione della località | 10% |
| Unicità ecologica | 10% |

**MCI = 100 × somma dei prodotti componente × peso.**

Il distacco positivo `delta` viene trasformato in `1 − exp(−delta / 8)`. La concentrazione usa la mediana delle distanze dei candidati dal punto scelto, rapportata alla scala dell'area. L'unicità diminuisce all'aumentare dei candidati con score non inferiore allo score scelto meno `max(2 punti GSS, 3% del suo valore assoluto)`.

La completezza conta dati e confronti disponibili, escludendo componenti non applicabili. Una scelta manuale non può aumentare artificialmente l'MCI: il servizio limita a 85 il valore nei percorsi identificati come manuali. MCI non è una probabilità calibrata di correttezza.

## 4. SSI: concentrazione delle soluzioni simili

Il **Solution Stability Index** seleziona le soluzioni con score non inferiore a quello scelto meno `max(2 punti GSS, 3% del suo valore assoluto)` e le raggruppa spazialmente. La soglia di raggruppamento dipende da passo e raggio del modello; non è una distanza fissa per tutte le analisi.

Valuta il cluster contenente il punto scelto:

**SSI = 100 × (0,50 × compattezza + 0,40 × dominanza + 0,10 × separazione).**

- **Compattezza:** diminuisce con il raggio che contiene il 90% delle distanze del cluster dal punto scelto.
- **Dominanza:** quota delle soluzioni selezionate contenuta nel cluster.
- **Separazione:** distanza dai nuclei concorrenti; se non esistono altri nuclei vale 1.

La scala di riferimento è il massimo tra raggio del modello, due passi di griglia e 250 m. La compattezza vale `exp(−raggio90 / scala)`; se esiste un nucleo concorrente, la separazione vale `1 − exp(−distanza / scala)`.

Con una sola soluzione distinta il servizio restituisce SSI 100: significa che non sono emerse alternative equivalenti, non che il punto sia certamente corretto. SSI descrive i cluster della singola analisi; non deriva da prove ripetute perturbando dati e parametri.

**MCI basso e SSI alto sono compatibili:** molti punti quasi equivalenti possono formare una zona compatta, senza che un singolo punto sia nettamente preferibile.

## 5. Incertezza località: componente geografica

L'implementazione point-radius misura la massima distanza dal **centro geografico corretto** all'estensione della località adottata. Il centro geografico e il punto ecologico possono essere diversi: controllali nella diagnostica.

Quando esiste una geometria documentata significativa viene usata come riferimento; per località puntuali senza estensione utilizzabile il plugin può usare l'area operativa effettiva. Anche una geometria documentata degenere può richiedere questo recupero. Il cerchio mostrato per la ricerca non coincide quindi necessariamente con tutta la geometria documentale usata nell'incertezza.

Nel percorso point-radius generale, il raggio geografico `r` e gli errori documentati sono combinati così:

**U = radice quadrata di (r² + errore_fonte² + errore_coordinate² + errore_misura² + errore_datum²).**

Tra accuratezza dichiarata dal fornitore ed errore di fonte esplicito, il servizio usa il maggiore come componente di fonte. La bounding box, quando usata come geometria, non viene sommata di nuovo come errore. Le componenti assenti non sono inventate; eventuali suggerimenti semantici restano separati. La risoluzione della griglia non viene aggiunta a U. Il servizio applica un minimo tecnico di 1 m, che non è una misura dell'accuratezza reale.

**Esempio:** raggio geografico 250 m e nessun errore aggiuntivo documentato danno circa 250 m. Con un errore indipendente di 30 m il risultato è circa 251,8 m.

**Eccezione della linea manuale:** GeoLichen usa una propria convenzione che imposta l'incertezza alla lunghezza totale dell'asse tracciato. L'offset definisce il corridoio e non è quel valore. Non applicare a questo caso l'esempio del cerchio e conserva il metodo riportato nei dettagli.

Il riferimento a GBIF indica la metodologia di georeferenziazione, non una certificazione del risultato. Controlla geometria, componenti e metodo prima di usare questa misura in un'esportazione Darwin Core.

## 6. Incertezza GeoLichen: R55–S65

Questo raggio descrive la dispersione dei candidati compatibili intorno al **punto ecologico scelto**, anche quando non è il rank 1.

1. Con score scelto `s0`, conserva i candidati con score almeno `0,65 × s0` (**S65**).
2. Calcola le distanze `d` dal punto scelto e la scala `lambda = max(2 × passo, mediana delle distanze compatibili)`.
3. Assegna a ogni candidato un peso proporzionale a `(score / s0)² × exp(−d / lambda)`; il codice protegge il denominatore quando s0 è zero.
4. Ordina per distanza e trova per interpolazione il raggio che raccoglie il **55% del peso complessivo** (**R55**).
5. Limita il raggio tra il minimo di campionamento `max(1 m, passo / √2)` e il 90° percentile delle distanze compatibili, mantenendo valido il limite minimo. Il valore finale è arrotondato a un decimale.

Con passo 10 m il minimo è circa 7,1 m; con passo 30 m è circa 21,2 m. Non sono accuratezze garantite. In assenza di candidati il servizio può restituire un valore di recupero con metodo segnalato: non è un normale risultato R55 e non va scambiato per un'analisi riuscita.

Le vecchie colonne R55/S70 sono riconosciute per compatibilità, ma il metodo corrente è **R55–S65**. Il 55% riguarda il peso del modello, non una probabilità del 55% di contenere la posizione reale. Non esportare automaticamente questa misura come `coordinateUncertaintyInMeters` e non sommarla all'incertezza località.

## 7. Leggere e documentare il risultato

Nella finestra candidato apri **Dettagli del risultato, GBIF e incertezza** e, quando disponibile, **Mostra spiegazione del risultato**. Conserva metodo, fonti, dati mancanti e versioni dei layer insieme alle coordinate. Il centroide non produce GSS, MCI, SSI o raggio ecologico.

Fonti operative: manuale completo, capitoli 14–15; servizi `scoring_model.py`, `model_confidence_service.py`, `solution_stability_service.py`, `model_uncertainty_service.py`, `uncertainty_service.py` e `gbif_georeferencing_service.py` della release 15.6.37. Per il riferimento generale: [GBIF Georeferencing Best Practices](https://docs.gbif.org/georeferencing-best-practices/1.0/en/). Le formule e i pesi di GeoLichen restano scelte del modello.

[Torna alla guida rapida](GUIDA_RAPIDA.md) · [Problemi e soluzioni](PROBLEMI_E_SOLUZIONI.md)
