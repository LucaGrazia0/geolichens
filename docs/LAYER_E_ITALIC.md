# GeoLichen - Come vengono usati i layer e il profilo ITALIC

[Torna alla guida rapida](GUIDA_RAPIDA.md)

L'analisi mette in relazione **le informazioni del campione**, **le esigenze ecologiche della specie** e **le caratteristiche del territorio**. Queste tre fonti hanno ruoli diversi: un'indicazione di ITALIC descrive ciò che la specie può preferire; un campo GIS descrive il territorio in cui ricade il candidato.

## 1. Dal cartellino al confronto ecologico

1. **Legge il record:** nome scientifico, località e informazioni disponibili, come quota, substrato, roccia o albero.
2. **Associa il profilo della specie:** consulta ITALIC e conserva la corrispondenza del nome e la fonte del profilo.
3. **Definisce i confronti pertinenti:** per esempio roccia per un sassicolo, suolo per un terricolo, supporto arboreo per un epifita. Le informazioni esplicite del record hanno priorità nei campi per cui sono riconosciute; il profilo integra le informazioni mancanti senza cambiare un substrato già risolto dal cartellino.
4. **Legge i dati per ogni candidato:** interroga i layer selezionati nella posizione del punto, campiona il DEM e misura le distanze dai percorsi.
5. **Valuta compatibilità e dati mancanti:** applica gli eventuali filtri preliminari, calcola i contributi pertinenti e ordina i candidati.

Un requisito non diventa un'osservazione: se la specie preferisce rocce silicee, il plugin deve anche trovare una litologia interpretabile nel candidato per effettuare quel confronto.

## 2. Quale campo viene letto in ogni layer

Per i layer poligonali il plugin cerca un elemento che contiene o interseca il candidato e legge il **campo selezionato nel pannello**. Se il punto non ricade in un elemento o il valore è vuoto/non interpretabile, il confronto può restare mancante. Poligoni sovrapposti o una legenda non decodificata richiedono un controllo dei dati.

Il dizionario dei campi suggerisce l'associazione tramite nomi, alias, tipo e un piccolo campione di valori. Non cambia la legenda della carta e non controlla tutti gli elementi. Le scelte confermate vengono conservate nel progetto QGIS.

| Ingresso | Dato da leggere | Come entra nell'analisi |
| --- | --- | --- |
| Geologia / Litologia | Campo descrittivo, per esempio LITOLOGIA, LITHOLOGY o GRUPPO_LITO | Confronto della litologia osservata con quella attesa; possibili informazioni indirette sulla reazione |
| Suolo / Acidità | pH numerico o classe di reazione, per esempio PH, PH_H2O o REAZIONE | Confronto della reazione del suolo per gruppi pertinenti |
| Alberi / Boschi | Tipo forestale o specie, per esempio TIP_RL, TIPO_FORESTALE o TREE_SPECIES | Contesto arboreo, compatibilità del supporto e distanza dal bosco |
| Fasce vegetazionali | Carta fitoclimatica con i campi `d_macrocli`, `d_macrocl1` e `d_macrocl2` | Confronto indicativo fra il termotipo del candidato e le fasce ITALIC della specie |
| DEM | Banda raster delle quote, senza campo della tabella attributi | Quota del candidato e stima di pendenza/esposizione; confronto altitudinale e macroscore Terreno |
| Accessibilità | Geometrie lineari dei layer scelti o dei percorsi OSM scaricati | Distanza dai percorsi, usata nel macroscore Accessibilità |

### Geologia / Litologia

Il testo letto viene interpretato con regole italiane e inglesi e ricondotto, quando possibile, alle categorie ecologiche **siliceo**, **calcareo** o **misto**. Per esempio, una descrizione di calcare e una di granito possono fornire indizi diversi sul substrato roccioso.

La categoria del candidato viene confrontata con quella attesa dal cartellino o dal profilo. Le descrizioni miste danno un'indicazione meno discriminante. Queste categorie servono al confronto ecologico: non costituiscono una classificazione petrologica completa delle rocce acide e basiche.

La litologia può anche fornire un'indicazione indiretta di reazione del suolo quando manca un dato migliore. Il motore riduce la qualità di questo indizio e, se la stessa litologia è già usata nel confronto litologico, evita di attribuirle un secondo contributo pH indipendente.

### Suolo / Acidità

Il campo scelto può contenere un **pH numerico** oppure una **classe testuale di reazione**, come acido, neutro o basico, anche con termini inglesi riconosciuti. Un codice di unità pedologica richiede invece una decodifica della fonte: il numero dell'unità non è una misura di pH.

La reazione osservata viene confrontata con la preferenza riconosciuta della specie. Il pH numerico è valutato rispetto agli intervalli previsti dal modello; la classe testuale consente un confronto più generale. Un campo che descrive realmente un substrato interpretabile può fornire anche quell'informazione, ma un valore di pH non prova da solo la presenza del supporto di raccolta.

Questo confronto pH riguarda **terricoli e muscicoli**. Il pH del suolo non viene trattato come misura della superficie rocciosa per un sassicolo, né della corteccia per un epifita. Se manca una preferenza riconosciuta o un dato del territorio utilizzabile, il contributo resta mancante/neutro.

### Alberi / Boschi

Dal campo selezionato GeoLichen cerca di riconoscere il tipo arboreo e il contesto forestale del candidato. Calcola la distanza dal bosco cartografato più vicino quando il substrato è corteccia, scorza, legno o legno morto. Il substrato riconosciuto sul cartellino ha la precedenza.

- Per un **epifita**, confronta il supporto arboreo atteso con quello riconosciuto nel layer. Una carta dei tipi forestali è un'informazione indiretta: non dimostra quale albero fosse presente nel punto preciso.
- Per un **lignicolo**, il bosco può sostenere la plausibilità del contesto, ma non certifica la presenza di legno morto.
- Quando il cartellino lascia il substrato indeterminato e tra i substrati di un profilo **ITALIC misto** compare un'opzione arborea o legnosa, la vicinanza al bosco può dare un contributo debole all'habitat. Il substrato del record rimane indeterminato.
- Per i gruppi **non legnosi**, non attribuisce un bonus arboreo generico. La copertura forestale può eventualmente contribuire al confronto di habitat quando è pertinente.

Non trovare un poligono di bosco non prova l'assenza di alberi isolati. Per i gruppi legnosi il motore evita anche di contare nuovamente lo stesso poligono come una seconda conferma indipendente dell'habitat.

### Fasce vegetazionali

GeoLichen legge la **Carta fitoclimatica d’Italia** nel poligono che contiene il candidato. Il macroclima determina quale campo descrive il termotipo. Questo viene confrontato con le fasce ordinali **1–6** di ITALIC, con esito coerente, parziale, fuori intervallo indicativo o non valutabile. La stessa lettura vale per la carta scaricata e per il GeoPackage locale. [Campi, sorgenti e corrispondenze](FITOCLIMATICA.md).

Il confronto è consultabile nella griglia e nel report. La quota del cartellino e il DEM continuano a fornire il controllo altimetrico.

### DEM: quota, pendenza ed esposizione

Il plugin legge la quota nel candidato seguendo la priorità dei raster selezionati. Se il primo non fornisce un valore valido, può usare un DEM successivo. Dai valori vicini stima pendenza ed esposizione.

La quota viene confrontata con quella riportata nel cartellino, con le tolleranze previste dal modello. Può contribuire sia al controllo preliminare di compatibilità sia al macroscore Terreno, che comprende anche pendenza ed esposizione quando valutabili. La quota letta viene proposta anche come dato di uscita nella conferma o nel centroide.

Un valore NoData resta un dato mancante. Il dettaglio del raster e il riferimento altimetrico limitano l'interpretazione: la quota non misura da sola il microhabitat del lichene.

### Accessibilità: percorsi locali e OSM

Il dato principale è la **distanza del candidato dalle geometrie lineari disponibili**. Non devi scegliere un campo attributo obbligatorio per questa misura. I dati OSM possono conservare anche nome, tipo e identificativo del percorso per la diagnostica; non tutti questi attributi costituiscono score autonomi.

La distanza dai percorsi entra in Accessibilità. La distanza e coerenza con la località restano nella componente geografica. Un percorso vicino non dimostra né la percorribilità reale né il suo uso da parte del raccoglitore.

## 3. Come ITALIC viene collegato ai parametri del territorio

ITALIC descrive substrati e intervalli ecologici della specie. Le sue scale di reazione, luce, aridità ed eutrofizzazione sono ordinali; la distribuzione altitudinale è espressa anche attraverso fasce. Le definizioni originali sono nella [guida ITALIC KeyMaker](https://italic.units.it/key-maker/info).

GeoLichen usa questi dati per riconoscere le preferenze e scegliere i confronti applicabili:

| Informazione della specie | Relazione con i dati territoriali |
| --- | --- |
| Substrato: roccia, suolo, muschio, corteccia o legno | Definisce il gruppo ecologico e il peso dei confronti pertinenti |
| Preferenza litologica / reazione riconosciuta | Confronto con litologia e, per i gruppi adatti, reazione del suolo |
| Indicazioni sul supporto arboreo | Confronto con tipo arboreo/forestale riconosciuto e contesto del bosco |
| Distribuzione altitudinale | Confronto indicativo tra le fasce ITALIC e il termotipo del poligono fitoclimatico |
| Habitat forestale o aperto | Confronto con copertura arborea effettivamente osservata, nei casi applicabili |
| Luce, aridità, eutrofizzazione e altri tratti | Informazioni consultabili; non diventano automaticamente misure territoriali o ulteriori macroscore |

La preferenza di reazione può essere riassunta in acida, basica o ampia quando il profilo lo consente. **Una classe ITALIC non viene letta come un valore di pH di laboratorio.** Nel confronto fitoclimatico le fasce ITALIC sono trattate come classi ordinali.

Nel pannello attuale non c'è un ingresso generico che misuri automaticamente umidità, illuminazione o deposizione di azoto in ogni candidato. Il confronto di habitat richiede un'evidenza del punto: caricare il profilo della specie non basta. Per esempio, l'umidità può essere confrontata solo se esiste un'osservazione pertinente disponibile; non viene misurata dal solo DEM.

ITALIC integra i confronti ma **non costituisce uno score aggiuntivo indipendente**. Alcuni valori intermedi possono rimanere nella diagnostica storica del motore: il ranking corrente usa il GSS ufficiale, non la somma di tutte le voci mostrate nei report.

## 4. Esempi di lettura

- **Campione su roccia con preferenza silicea:** la geologia descrive la roccia del candidato. Una litologia silicea può sostenere la compatibilità; la sola vicinanza a un bosco non assegna un bonus arboreo.
- **Campione terricolo con preferenza acida:** un pH del suolo interpretabile permette il confronto. Una carta che contiene soltanto un codice di unità non fornisce quel dato senza decodifica.
- **Campione epifita con albero annotato:** il cartellino conserva il riferimento al supporto; il tipo forestale può sostenerne il contesto, ma non certifica il singolo albero.

Gli esempi illustrano il funzionamento, non documentano raccolte reali. Dati mancanti non producono una falsa conferma: il loro contributo resta neutro e la copertura informativa va letta nella spiegazione del risultato. Pesi e formule sono nella pagina [Score e incertezze](SCORE_E_INCERTEZZE.md).

## 5. Attenzione alla data dei layer nei record storici

Un cartellino storico descrive il territorio alla data della raccolta; un layer recente può rappresentare una situazione cambiata, soprattutto per boschi, sentieri e uso del suolo. GeoLichen non ricostruisce automaticamente la cartografia dell'epoca.

Conserva data e fonte del record e dei layer, confronta eventuali carte storiche e documenta le interpretazioni. La compatibilità con il paesaggio attuale sostiene una proposta, ma non dimostra che quel paesaggio o percorso esistesse al momento della raccolta.

## 6. Dove controllare che il confronto sia avvenuto

Apri **Profilo ITALIC** per verificare taxon, fonte e informazioni recuperate. Nei dettagli del candidato e nella spiegazione del risultato controlla dati letti, fonti, componenti valutate, mancanti o non applicabili. Un layer selezionato non garantisce da solo un contributo valido al calcolo.

Questa pagina descrive il comportamento verificato nei servizi della release 15.6.37, in particolare `habitat_suitability_service.py`, `ecology_engine.py`, `ecological_layer_decision_service.py`, `environmental_evidence_service.py`, `soil_service.py` e `scoring_model.py`. I criteri di riconoscimento e i pesi sono scelte del modello, non prescrizioni di ITALIC.

[Torna alla guida rapida](GUIDA_RAPIDA.md) · [Score e incertezze](SCORE_E_INCERTEZZE.md) · [Problemi e soluzioni](PROBLEMI_E_SOLUZIONI.md)
