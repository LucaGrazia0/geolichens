from pathlib import Path

from qgis.PyQt.QtCore import QSize, Qt, QSettings
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt import sip
from ..services.search_area_service import SearchAreaService
from ..services.overpass_provider import DRESEL_REGIONS
from .collapsible_section import CollapsibleSection
from qgis.PyQt.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDockWidget,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTextEdit,
    QListWidget,
    QListWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)


class MainDock(QDockWidget):
    ENVIRONMENT_PREFIXES = ('Geology', 'Soil', 'Trees')

    def capture_session_state(self):
        """Retain controls in process memory across plugin reloads."""
        state = {}
        for name, widget in vars(self).items():
            if isinstance(widget, QLineEdit) and name != 'txtSuitabilityGridStep':
                state[name] = ('text', widget.text())
            elif isinstance(widget, QComboBox):
                if name in ('cmbRecordLayer', 'cmbMunicipalityBoundaryLayer', 'cmbSearchBoundaryLayer', 'cmbOnlineAreaLayer', 'cmbFitoclimateLayer') or name in (
                        'cmb' + prefix + 'Layer' for prefix in self.ENVIRONMENT_PREFIXES):
                    state[name] = ('source', widget.currentData())
                else:
                    state[name] = ('combo', widget.currentText())
            elif isinstance(widget, QCheckBox):
                state[name] = ('checked', widget.isChecked())
            elif isinstance(widget, QListWidget):
                state[name] = ('items', [(widget.item(i).text(), widget.item(i).checkState())
                                         for i in range(widget.count())])
        return state

    def restore_session_state(self, state):
        for name, (kind, value) in state.items():
            if name in ('cmbDemMode', 'cmbOsmRegion', 'cmbFitoclimateMode'):
                continue  # Project DEM settings take precedence over a previous dock.
            # The controller restores these by project/layer identity, giving
            # saved project mappings precedence over an old dock's text state.
            if name in ('cmb' + prefix + suffix for prefix in self.ENVIRONMENT_PREFIXES
                        for suffix in ('Layer', 'Field')):
                continue
            widget = getattr(self, name, None)
            if widget is None:
                continue
            if kind == 'text':
                widget.setText(value)
            elif kind in ('combo', 'source'):
                if name == 'cmbSuitabilityView' and value == 'Heatmap':
                    value = 'Suitability Surface'
                index = widget.findData(value) if kind == 'source' else widget.findText(value)
                if index >= 0:
                    widget.setCurrentIndex(index)
            elif kind == 'checked':
                widget.setChecked(value)
            elif kind == 'items':
                remaining = [widget.takeItem(0) for _ in range(widget.count())]
                for text, checked in value:
                    item = next((item for item in remaining if item.text() == text), None)
                    if item is not None:
                        remaining.remove(item)
                        item.setCheckState(checked)
                        widget.addItem(item)
                for item in remaining:
                    widget.addItem(item)

    def __init__(self, iface, parent=None):
        super().__init__('GeoLichen', parent or iface.mainWindow())
        self.iface = iface
        self.setMinimumWidth(420)

        outer = QWidget()
        outer_layout = QVBoxLayout(outer)
        outer_layout.setContentsMargins(8, 8, 8, 8)
        outer_layout.setSpacing(8)

        # ------------------------------------------------------------
        # CONFIGURAZIONE
        # ------------------------------------------------------------
        self.configurationSection = CollapsibleSection('Configurazione layer e campi tabella record', full_width=True)
        gb_config = self.configurationSection
        config_form = QFormLayout()
        gb_config.content_layout.addLayout(config_form)
        config_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)

        self.lblGeocoderSource = QLabel('Località: Photon / OpenStreetMap · © OpenStreetMap contributors')
        self.lblGeocoderSource.setWordWrap(True)
        self.lblGeocoderSource.setToolTip('Servizio pubblico dimostrativo per uso moderato; per uso intensivo configura una tua istanza Photon.')

        self.cmbSearchArea = QComboBox()
        self.cmbSearchArea.addItems(SearchAreaService.names())
        self.cmbSearchArea.setCurrentText(SearchAreaService.DEFAULT_AREA)
        self.cmbSearchBoundaryLayer = QComboBox()
        self.cmbSearchBoundaryLayer.setToolTip('Limita i risultati alle geometrie selezionate, o a tutto il layer se non hai selezionato poligoni.')

        self.chkLimitSearchArea = QCheckBox('Limita la ricerca all’area selezionata')
        self.chkLimitSearchArea.setToolTip('Limita le località cercate all’area geografica scelta.')
        self.chkLimitSearchArea.setChecked(True)
        self.chkAutoExpandSearchArea = QCheckBox('Espandi automaticamente se nessun\nrisultato plausibile')
        self.chkAutoExpandSearchArea.setToolTip('Allarga la ricerca se non trova località plausibili nell’area scelta.')
        self.chkAutoExpandSearchArea.setChecked(True)

        self.txtBbox = QLineEdit(
            SearchAreaService.bbox_to_text(
                SearchAreaService.bbox_for(SearchAreaService.DEFAULT_AREA)
            )
        )
        self.txtBbox.setPlaceholderText('xmin,ymin,xmax,ymax')
        self.txtBbox.setEnabled(False)

        self.btnConfigureFields = QPushButton('⚙  Configura campi input')
        self.btnConfigureFields.setToolTip('Associa le colonne della tabella a località, specie e altri dati del record.')

        config_form.addRow(self.lblGeocoderSource)
        config_form.addRow('Area di ricerca delle località', self.cmbSearchArea)
        config_form.addRow(self.chkLimitSearchArea)
        config_form.addRow(self.chkAutoExpandSearchArea)
        config_form.addRow('BBox personalizzata', self.txtBbox)
        self.btnDrawSearchBox = QPushButton('Disegna box sulla mappa…')
        config_form.addRow(self.btnDrawSearchBox)
        config_form.addRow('Layer poligonale', self.cmbSearchBoundaryLayer)
        self._search_area_form = config_form
        self.update_search_area_bbox()
        self.cmbMunicipalityBoundaryLayer = QComboBox()
        self.cmbMunicipalityBoundaryLayer.addItem('Nessun layer dei confini comunali', '')
        self.cmbMunicipalityBoundaryField = QComboBox()
        self.cmbMunicipalityBoundaryLayer.setToolTip('Layer poligonale dei confini comunali caricato nel progetto; facoltativo.')
        self.cmbMunicipalityBoundaryField.setToolTip('Colonna con il nome del comune. Serve a verificare i candidati, mantenendo il buffer circolare.')
        self.chkUseLocalityArchive = QCheckBox('Usa l’archivio delle località\nconfermate e salva le nuove scelte')
        self.chkUseLocalityArchive.setChecked(QSettings().value('geolichen/use_locality_archive', True, type=bool))
        self.chkUseLocalityArchive.setToolTip('Conserva nel profilo QGIS i punti geografici che confermi, disponibili anche dopo la chiusura e senza rete.')
        self.btnLocalityArchive = QPushButton('Archivio località confermate…')
        self.btnLocalityArchive.setToolTip('Consulta o rimuovi le località memorizzate; ogni record conserva la propria analisi ecologica.')
        config_form.addRow('Confini comunali (facoltativo)', self.cmbMunicipalityBoundaryLayer)
        config_form.addRow('Campo nome comune', self.cmbMunicipalityBoundaryField)
        config_form.addRow(self.chkUseLocalityArchive)
        config_form.addRow(self.btnLocalityArchive)
        config_form.addRow(self.btnConfigureFields)
        self.btnPrepareSpecimens = QPushButton('Prepara tabella campioni…')
        self.btnPrepareSpecimens.setToolTip('Importa una trascrizione e crea una copia di lavoro GeoPackage.')
        config_form.addRow(self.btnPrepareSpecimens)
        outer_layout.addWidget(gb_config)

        # ------------------------------------------------------------
        # GEOREFERENZIAZIONE - controller operativo principale
        # ------------------------------------------------------------
        gb_geo = QGroupBox('Georeferenziazione Località')
        gb_geo.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        self.georeferencingGroup = gb_geo
        geo_layout = QVBoxLayout(gb_geo)
        geo_layout.setSpacing(8)

        source_form = QFormLayout()
        self.cmbRecordLayer = QComboBox()
        self.cmbRecordLayer.setToolTip('Tabella da cui leggere la riga selezionata e in cui salvare i risultati.')
        source_form.addRow('Tabella record', self.cmbRecordLayer)
        geo_layout.addLayout(source_form)

        self.btnAnalyze = QPushButton('Ricerca della località')
        self.btnAnalyze.setToolTip('Cerca la località della riga selezionata e definisce l’area di ricerca.')
        self.btnAnalyze.setFixedHeight(52)
        self.btnAnalyze.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.btnUseLocalityCentroid = QPushButton()
        self.btnUseLocalityCentroid.setIcon(QIcon(str(Path(__file__).parent / 'icons' / 'locality_centroid.png')))
        self.btnUseLocalityCentroid.setIconSize(QSize(40, 40))
        self.btnUseLocalityCentroid.setFixedHeight(52)
        self.btnUseLocalityCentroid.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.btnUseLocalityCentroid.setAccessibleName('Sono a posto così — centroide della località')
        self.btnUseLocalityCentroid.setToolTip(
            'Sono a posto così: concludi con il centroide del buffer e la quota DEM, senza ranking ecologico')
        self.localityActionsLayout = QHBoxLayout()
        self.localityActionsLayout.setSpacing(8)
        self.localityActionsLayout.addWidget(self.btnAnalyze, 4)
        self.localityActionsLayout.addWidget(self.btnUseLocalityCentroid, 1)
        geo_layout.addLayout(self.localityActionsLayout)

        self.lblBufferGridInfo = QLabel('Buffer: nessuna area definita • Passo griglia: —')
        self.lblBufferGridInfo.setWordWrap(True)
        self.lblBufferGridInfo.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.lblBufferGridInfo.setToolTip(
            'Superficie dell’area di ricerca corrente e passo base della griglia. '
            'Il raffinamento locale può usare passi più piccoli. Per le aree automatiche '
            'il raggio di riferimento è metà del lato maggiore del rettangolo che le contiene.'
        )
        geo_layout.addWidget(self.lblBufferGridInfo)

        # Strumenti mantenuti per compatibilità con il controller, ma non
        # più mostrati nell'interfaccia principale.
        self.btnItalic = QPushButton('Leggi profilo ITALIC')
        self.btnItalic.setToolTip('Scarica il profilo ecologico ITALIC della specie del record corrente.')
        self.btnItalic.setVisible(False)
        self.btnRedefineBuffer = QPushButton('Ridefinisci buffer')
        self.btnRedefineBuffer.setToolTip('Avvia la ridefinizione del buffer dalla mappa.')
        self.btnRedefineBuffer.setVisible(False)
        self.txtHeatmapRadius = QLineEdit('18')
        self.txtHeatmapRadius.setVisible(False)
        self.txtHeatmapOpacity = QLineEdit('60')
        self.txtHeatmapOpacity.setVisible(False)

        self.manualGeometrySection = CollapsibleSection('Punto e linea manuali')
        manual_layout = self.manualGeometrySection.content_layout
        geo_layout.addWidget(self.manualGeometrySection)

        # Punto manuale
        point_box = QGroupBox('Punto manuale')
        point_form = QFormLayout(point_box)
        self.txtManualBuffer = QLineEdit('250')
        self.txtManualBuffer.setPlaceholderText('Raggio in metri')
        self.btnManualPoint = QPushButton('Punto manuale + buffer')
        self.btnManualPoint.setToolTip('Scegli un centro sulla mappa e crea un buffer con il raggio indicato.')
        point_form.addRow('Buffer (m)', self.txtManualBuffer)
        point_form.addRow(self.btnManualPoint)
        manual_layout.addWidget(point_box)

        # Linea manuale
        line_box = QGroupBox('Linea manuale')
        line_form = QFormLayout(line_box)
        self.txtManualLineOffset = QLineEdit('500')
        self.txtManualLineOffset.setPlaceholderText('Offset laterale in metri')
        self.btnManualLine = QPushButton('Linea manuale + offset')
        self.btnManualLine.setToolTip('Disegna una linea sulla mappa e crea un’area di ricerca con l’offset indicato.')
        line_form.addRow('Offset (m)', self.txtManualLineOffset)
        line_form.addRow(self.btnManualLine)
        manual_layout.addWidget(line_box)

        model_form = QFormLayout()
        self.txtSuitabilityGridStep = QLineEdit('10', gb_geo)
        self.txtSuitabilityGridStep.setVisible(False)
        self.txtSuitabilityGridStep.setPlaceholderText('Passo griglia in metri')
        self.cmbSuitabilityView = QComboBox()
        self.cmbSuitabilityView.addItems(['Punti candidati', 'Suitability Surface', 'Entrambi'])
        self.cmbSuitabilityView.setToolTip(
            'Suitability Surface visualizza una heatmap dell’idoneità ecologica nell’area di ricerca.')
        self.cmbSuitabilityView.setItemData(
            1, 'Visualizza una heatmap dell’idoneità ecologica nell’area di ricerca.', Qt.ItemDataRole.ToolTipRole)
        self.cmbSuitabilityView.setCurrentText('Punti candidati')
        model_form.addRow('Visualizzazione', self.cmbSuitabilityView)
        geo_layout.addLayout(model_form)
        self.lblOsmCoverage = QLabel('')
        self.lblOsmCoverage.setWordWrap(True)
        geo_layout.addWidget(self.lblOsmCoverage)
        self.btnRetryBufferTrails = QPushButton('Riprova sentieri per il buffer')
        self.btnRetryBufferTrails.hide()
        geo_layout.addWidget(self.btnRetryBufferTrails)
        self.lblOsmTrailsInfo = QLabel('')
        self.lblOsmTrailsInfo.setWordWrap(True)
        self.lblOsmTrailsInfo.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.lblOsmTrailsInfo.setVisible(False)
        geo_layout.addWidget(self.lblOsmTrailsInfo)

        outer_layout.addWidget(gb_geo)

        self.ecologicalAnalysisGroup = QGroupBox('Analisi ecologica')
        self.ecologicalAnalysisGroup.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        ecological_layout = QVBoxLayout(self.ecologicalAnalysisGroup)
        ecological_layout.setSpacing(8)
        self.btnHabitatSuitability = QPushButton('Analisi ecologica\nstep by step')
        self.btnHabitatSuitability.setAccessibleName('Analisi ecologica step by step')
        self.btnHabitatSuitability.setToolTip(
            'Cerca la località se manca il buffer del record. Poi calcola la griglia e scegli un candidato sulla mappa.')
        self.btnAutomaticPoint = QPushButton('Analisi ecologica\nautomatica')
        self.btnAutomaticPoint.setAccessibleName('Analisi ecologica automatica')
        self.btnAutomaticPoint.setToolTip(
            'Ricerca la località, calcola la griglia e salva il punto di rank 1 nella riga selezionata.')
        self.ecologicalActionsLayout = QHBoxLayout()
        self.ecologicalActionsLayout.setSpacing(8)
        for button in (self.btnHabitatSuitability, self.btnAutomaticPoint):
            button.setMinimumHeight(40)
            button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            self.ecologicalActionsLayout.addWidget(button, 1)
        ecological_layout.addLayout(self.ecologicalActionsLayout)

        self.btnRunSpecimenBatch = QPushButton('Punto più probabile · Analisi in sequenza…')
        self.btnRunSpecimenBatch.setToolTip('Calcola e salva il punto di rank 1, una riga alla volta.')
        self.btnRunSpecimenBatch.setMinimumHeight(32)
        ecological_layout.addWidget(self.btnRunSpecimenBatch)

        self.lblCandidatePreview = QLabel('')
        self.lblCandidatePreview.setWordWrap(True)
        self.lblCandidatePreview.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.lblCandidatePreview.setToolTip(
            'Coordinate del candidato in WGS84 (EPSG:4326). L’incertezza GeoLichen '
            'è il raggio del modello R55–S65, distinto dall’incertezza della località.')
        self.lblCandidatePreview.setVisible(False)
        ecological_layout.addWidget(self.lblCandidatePreview)

        self.btnReuseConfirmedPoint = QPushButton('Copia su altri record')
        self.btnReuseConfirmedPoint.setToolTip('Scegli un punto già confermato e copiane i dati su una o più righe.')
        self.btnReuseConfirmedPoint.setMinimumHeight(32)
        ecological_layout.addWidget(self.btnReuseConfirmedPoint)
        outer_layout.addWidget(self.ecologicalAnalysisGroup)

        self.lblOperationalStatus = QLabel('Pronto')
        self.lblOperationalStatus.setWordWrap(True)
        outer_layout.addWidget(self.lblOperationalStatus)

        # ------------------------------------------------------------
        # LAYER AMBIENTALI - invariati
        # ------------------------------------------------------------
        # Keep every existing widget and controller binding, grouped by layer.
        layers_layout = gb_config.content_layout
        self.cmbGeologyLayer = QComboBox()
        self.cmbGeologyField = QComboBox()
        self.btnCreateGroupLito = QPushButton('Crea / aggiorna GRUPPO_LITO')
        self.btnCreateGroupLito.setToolTip('Crea o aggiorna il campo GRUPPO_LITO nel layer geologico selezionato.')
        self.lblGroupLitoInfo = QLabel('-')
        self.lblGroupLitoInfo.setWordWrap(True)
        self.cmbSoilLayer = QComboBox()
        self.cmbSoilField = QComboBox()
        self.cmbTreesLayer = QComboBox()
        self.cmbTreesField = QComboBox()
        self.cmbDeadwoodLayer = QComboBox()
        self.cmbDeadwoodLayer.setToolTip('Layer poligonale di rilievi positivi di legno morto. '
                                        'Usa soltanto poligoni che documentano una presenza.')
        self.chkUseOsmTrails = QCheckBox('Usa i sentieri OSM nell’analisi')
        self.chkUseOsmTrails.setToolTip('Usa i dati OpenStreetMap per calcolare le distanze dai percorsi.')
        self.chkUseOsmTrails.setChecked(True)
        self.cmbOsmTrailMode = QComboBox()
        self.cmbOsmTrailMode.addItem('Scarica per un’area di interesse', 'area')
        self.cmbOsmTrailMode.addItem('Scarica con il buffer', 'buffer')
        self.cmbOsmTrailMode.setToolTip('Scegli quando preparare i sentieri. Fitoclima e litologia usano le loro sorgenti.')
        self.cmbOsmRegion = QComboBox()
        for label, endpoint in DRESEL_REGIONS:
            self.cmbOsmRegion.addItem('Dresel — ' + label, endpoint)
        self.cmbOsmRegion.setToolTip('Seleziona l’estratto che copre tutta l’area di ricerca. '
            'I confini seguono Geofabrik; un servizio fuori copertura può restituire un risultato vuoto.')
        self.lblOsmAttribution = QLabel('© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a> '
            '· <a href="https://opendatacommons.org/licenses/odbl/1-0/">ODbL 1.0</a><br>'
            'Servizio: <a href="https://ovp.dresel.systems/faq.html">Dresel Overpass — condizioni d’uso</a>')
        self.lblOsmAttribution.setWordWrap(True)
        self.lblOsmAttribution.setOpenExternalLinks(True)
        self.lblOsmDownloadNotice = QLabel('Prima dell’analisi definisci l’area di interesse e scarica i sentieri. '
            'Il primo download può richiedere tempo; le analisi successive usano il layer temporaneo senza altre richieste.')
        self.lblOsmDownloadNotice.setWordWrap(True)
        self.lblOsmDownloadNotice.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.lblOsmDownloadNotice.setAccessibleName('Avviso tempi download sentieri OSM')
        self.lblOsmDownloadNotice.setStyleSheet(
            'QLabel { background-color: rgba(255, 193, 7, 40); border: 1px solid #b58700; '
            'border-radius: 4px; padding: 6px; }'
        )
        self.lblOsmDownloadNotice.setVisible(self.chkUseOsmTrails.isChecked())
        self.chkUseOsmTrails.toggled.connect(self.lblOsmDownloadNotice.setVisible)
        self.chkShowOsmTrails = QCheckBox('Mostra layer OSM scaricato')
        self.chkShowOsmTrails.setToolTip('Mostra sulla mappa i dati OpenStreetMap scaricati per l’area di ricerca.')
        self.chkShowOsmTrails.setChecked(True)
        self.cmbDemLayer = QComboBox()
        self.cmbDemLayer.setVisible(False)
        self.lstDemLayers = QListWidget()
        self.lstDemLayers.setMinimumHeight(90)
        self.lstDemLayers.setMaximumHeight(160)
        self.lstDemLayers.setDragDropMode(QListWidget.DragDropMode.InternalMove)
        def layer_box(title, rows, hint=None):
            box = QGroupBox(title)
            form = QFormLayout(box)
            form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
            for label, widget in rows:
                if label:
                    form.addRow(label, widget)
                else:
                    form.addRow(widget)
            if hint:
                text = QLabel(hint)
                text.setWordWrap(True)
                form.addRow(text)
            layers_layout.addWidget(box)
            return box

        self.btnDefineOnlineArea = QPushButton('Definisci area di interesse…')
        self.btnDefineOnlineArea.setToolTip('Disegna un’area comune per i sentieri e le carte MASE.')
        self.btnDownloadOnlineArea = QPushButton('Scarica i layer nell’area')
        self.cmbOnlineAreaLayer = QComboBox()
        self.btnUseOnlineAreaLayer = QPushButton('Usa poligono del layer…')
        self.btnUseOnlineAreaLayer.setToolTip('Usa i poligoni selezionati, o tutto il layer se non hai selezionato poligoni.')
        self.btnPrintDownloadError = QPushButton('Stampa errore…')
        self.btnPrintDownloadError.setEnabled(False)
        self.btnDownloadOnlineArea.setToolTip('Scarica una sola volta i dati selezionati e li collega ai rispettivi campi.')
        self.btnOpenEnvironmentalArchive = QPushButton('Usa archivio ambientale locale…')
        self.btnOpenEnvironmentalArchive.setToolTip('Apre il GeoPackage e collega fitoclima, geologia e suoli al progetto.')
        self.btnOpenNationalArchive = QPushButton('Prepara carte nazionali offline…')
        self.btnOpenNationalArchive.setToolTip('Al primo uso scarica la litologia ISPRA e la unisce alla copia ufficiale del fitoclima MASE/CNR. '
                                               'Le due carte vengono associate al progetto e riutilizzate dal disco.')
        self.chkAreaTrails = QCheckBox('Sentieri OSM')
        self.chkAreaTrails.setToolTip('Scarica i sentieri tramite Dresel nella regione selezionata.')
        self.chkAreaFitoclimate = QCheckBox('Carta fitoclimatica')
        self.chkAreaFitoclimate.setToolTip('Scarica la carta fitoclimatica per mostrare macroclima e termotipo dei candidati.')
        self.chkAreaGeology = QCheckBox('Carta geolitologica')
        self.chkAreaGeology.setToolTip('Scarica i poligoni MASE per l’area di interesse e collega il campo descrizione all’analisi ecologica.')
        self.onlineAreaDownloads = {'trails': self.chkAreaTrails, 'fitoclimate': self.chkAreaFitoclimate,
                                    'geology': self.chkAreaGeology}
        self.lblOnlineAreaInfo = QLabel('Disegna l’area di lavoro sulla mappa.')
        self.lblOnlineAreaInfo.setWordWrap(True)
        self.onlineAreaBox = layer_box('Area di interesse e dati online', [
            ('', self.btnDefineOnlineArea), ('Layer poligonale', self.cmbOnlineAreaLayer),
            ('', self.btnUseOnlineAreaLayer), ('', self.lblOnlineAreaInfo),
            ('', QLabel('Layer da scaricare')),
        ])
        area_form = self.onlineAreaBox.layout()
        self.onlineLayerStatus = {}
        for role, check in self.onlineAreaDownloads.items():
            check.setChecked(True)
            status = QLabel('—')
            status.setWordWrap(True)
            self.onlineLayerStatus[role] = status
            area_form.addRow(check, status)
        area_form.addRow(self.btnDownloadOnlineArea)
        area_form.addRow(self.btnPrintDownloadError)
        area_form.addRow(self.btnOpenNationalArchive)
        area_form.addRow(self.btnOpenEnvironmentalArchive)
        self.chkMaseOffline = QCheckBox('Usa fitoclima e litologia offline')
        self.chkMaseOffline.setToolTip('Usa i file locali e i ritagli conservati su disco. Questa opzione riguarda fitoclima e geolitologia.')
        area_form.addRow(self.chkMaseOffline)
        area_form.addRow(QLabel('Sorgenti per l’analisi'))

        self.localInputsSection = CollapsibleSection('Impostazioni avanzate layer', full_width=True)
        layers_layout.addWidget(self.localInputsSection)
        layers_layout = self.localInputsSection.content_layout

        self.environmentFieldInfo = {}
        for role in ('geology', 'soil', 'trees'):
            label = QLabel('')
            label.setWordWrap(True)
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setVisible(False)
            self.environmentFieldInfo[role] = label

        self.geologyBox = layer_box('Geologia / Litologia', [
            ('Layer', self.cmbGeologyLayer), ('Campo litologico', self.cmbGeologyField),
            ('', self.environmentFieldInfo['geology']),
            ('', self.btnCreateGroupLito), ('Esito', self.lblGroupLitoInfo),
        ], 'Riconoscimento automatico delle descrizioni italiane e inglesi durante l’analisi. '
           'La creazione di GRUPPO_LITO è facoltativa.')
        self.soilBox = layer_box('Suolo / Acidità', [
            ('Layer', self.cmbSoilLayer), ('Campo pH / suolo', self.cmbSoilField),
            ('', self.environmentFieldInfo['soil']),
        ], 'Lettura automatica del pH numerico o delle classi acido, neutro e basico.')
        self.treesBox = layer_box('Alberi / Boschi', [
            ('Layer', self.cmbTreesLayer), ('Campo alberi', self.cmbTreesField),
            ('', self.environmentFieldInfo['trees']),
            ('Rilievi di legno morto', self.cmbDeadwoodLayer),
        ])
        self.cmbFitoclimateMode = QComboBox()
        self.cmbFitoclimateLayer = QComboBox()
        self.cmbFitoclimateLayer.setToolTip('Seleziona una carta locale con macroclima e termotipo. Ha precedenza sulla carta scaricata.')
        self.cmbFitoclimateMode.addItem('Layer locali già caricati', 'off')
        self.cmbFitoclimateMode.addItem('Carta dell’area (macroclima e termotipo)', 'automatic')
        self.cmbFitoclimateMode.addItem('Carta locale già conservata', 'manual')
        self.cmbFitoclimateMode.addItem('Archivio ambientale locale', 'archive')
        self.cmbFitoclimateMode.setToolTip('Legge il macroclima e il termotipo dei candidati nei poligoni della carta.')
        self.btnDownloadFitoclimateArea = QPushButton('Apri carta fitoclimatica offline…')
        self.btnDownloadFitoclimateArea.setToolTip('Apri un GeoPackage o un GeoJSON già conservato per usare la carta offline.')
        self.btnOpenGeolithology = QPushButton('Apri carta geolitologica offline…')
        self.btnOpenGeolithology.setToolTip('Apri un GeoPackage o GeoJSON poligonale con il campo descrizione.')
        self.lblFitoclimateInfo = QLabel('Carta MASE/CNR, 1:250.000, CC BY 4.0. HTTP pubblico: invia solo l’area. '
                                        'Prepara i dati nell’area di interesse. '
                                        'Il termotipo fornisce un confronto indicativo con le fasce ITALIC.')
        self.lblFitoclimateInfo.setWordWrap(True)
        climate_policy = self.lblFitoclimateInfo.sizePolicy()
        climate_policy.setHorizontalPolicy(QSizePolicy.Policy.Ignored)
        climate_policy.setHeightForWidth(True)
        self.lblFitoclimateInfo.setSizePolicy(climate_policy)
        self.fitoclimateBox = layer_box('Fasce vegetazionali / Carta fitoclimatica', [
            ('Carta fitoclimatica locale', self.cmbFitoclimateLayer),
            ('', self.lblFitoclimateInfo),
        ])
        self.demBox = layer_box('Modelli digitali del terreno (DEM)', [
            ('Priorità dall’alto', self.lstDemLayers),
        ])
        self.cmbDemMode = QComboBox()
        self.cmbDemMode.addItem('DEM locali già caricati', 'local')
        self.cmbDemMode.addItem('TINItaly automatico al buffer', 'automatic')
        self.cmbDemMode.addItem('TINItaly locale già conservato', 'manual')
        self.cmbDemMode.setToolTip('TINItaly fornisce quote numeriche a 10 m per l’Italia. '
                                   'I DEM locali selezionati mantengono la priorità.')
        self.btnDownloadDemArea = QPushButton('Seleziona TINItaly locale già conservato…')
        self.btnDownloadDemArea.setToolTip('Apri un GeoTIFF TINItaly già conservato.')
        self.lblDemInfo = QLabel('TINItaly: quote numeriche a 10 m. In modalità automatica il DEM viene preparato quando crei il buffer. '
                                'I DEM locali selezionati mantengono la priorità. '
                                'I riquadri disponibili nell’archivio vengono riutilizzati. © INGV, CC BY 4.0.')
        self.lblDemInfo.setWordWrap(True)
        self.lblDemInfo.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        dem_form = self.demBox.layout()
        dem_form.addRow(self.lblDemInfo)
        area_form.addRow('DEM', self.cmbDemMode)
        area_form.addRow(self.btnDownloadDemArea)
        area_form.addRow('Accessibilità', self.chkUseOsmTrails)
        area_form.addRow('Sentieri OSM', self.cmbOsmTrailMode)
        area_form.addRow('Regione OSM', self.cmbOsmRegion)
        area_form.addRow(self.chkShowOsmTrails)
        area_form.addRow(self.lblOsmDownloadNotice)
        area_form.addRow(self.lblOsmAttribution)
        area_form.addRow('Fitoclima', self.cmbFitoclimateMode)
        area_form.addRow(self.btnDownloadFitoclimateArea)
        area_form.addRow(self.btnOpenGeolithology)
        self.cmbDemMode.currentIndexChanged.connect(
            lambda: self.btnDownloadDemArea.setVisible(self.cmbDemMode.currentData() == 'manual'))
        self.btnDownloadDemArea.setVisible(False)
        self.btnClearDownloadCache = QPushButton('Svuota cache…')
        self.btnClearDownloadCache.setToolTip('Controlla e cancella le risposte scaricate da GeoLichen. '
                                              'DEM e carte automatici sono facoltativi; dati manuali e file in uso restano protetti.')
        layers_layout = gb_config.content_layout
        self.cacheBox = layer_box('Cache dei download', [('', self.btnClearDownloadCache)])

        # ------------------------------------------------------------
        # PROFILO ITALIC - invariato, letto dalla pipeline
        # ------------------------------------------------------------
        self.italicSection = CollapsibleSection('Profilo ITALIC')
        gb_italic = self.italicSection
        italic_form = QFormLayout()
        gb_italic.content_layout.addLayout(italic_form)
        self.lblItalicTaxon = QLabel('-')
        self.lblItalicTaxon.setWordWrap(True)
        self.lblItalicSubstrata = QLabel('-')
        self.lblItalicSubstrata.setWordWrap(True)
        self.lblItalicRock = QLabel('-')
        self.lblItalicRock.setWordWrap(True)
        self.lblItalicTree = QLabel('-')
        self.lblItalicTree.setWordWrap(True)
        self.lblItalicEcology = QTextEdit()
        self.lblItalicEcology.setReadOnly(True)
        self.lblItalicEcology.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.lblItalicEcology.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.lblItalicEcology.setMinimumHeight(140)
        self.lblItalicEcology.setMaximumHeight(260)
        self.lblItalicUrl = QLabel('-')
        self.lblItalicUrl.setWordWrap(True)
        italic_form.addRow('Taxon ITALIC', self.lblItalicTaxon)
        italic_form.addRow('Substrata', self.lblItalicSubstrata)
        italic_form.addRow('Roccia', self.lblItalicRock)
        italic_form.addRow('Albero', self.lblItalicTree)
        italic_form.addRow('Note ecologiche', self.lblItalicEcology)
        italic_form.addRow('Fonte', self.lblItalicUrl)
        outer_layout.addWidget(gb_italic)

        # ------------------------------------------------------------
        # RISULTATO - Esito + Punto ecologico condensati
        # ------------------------------------------------------------
        gb_result = QGroupBox('Risultato')
        result_layout = QVBoxLayout(gb_result)
        result_form = QFormLayout()

        self.lblStatus = QLabel('Pronto')
        self.lblStatus.setWordWrap(True)
        self.lblFoundPlace = QLabel('-')
        self.lblFoundPlace.setWordWrap(True)
        self.lblMatchType = QLabel('-')
        self.lblMatchType.setWordWrap(True)
        self.lblHabitatSuitability = QLabel('-')
        self.lblHabitatSuitability.setWordWrap(True)

        result_form.addRow('Stato', self.lblStatus)
        result_form.addRow('Luogo trovato', self.lblFoundPlace)
        result_form.addRow('Tipo match', self.lblMatchType)
        result_form.addRow('Punto ecologico', self.lblHabitatSuitability)
        result_layout.addLayout(result_form)

        self.btnResultDetails = QToolButton()
        self.btnResultDetails.setText('Dettagli')
        self.btnResultDetails.setToolTip('Mostra o nasconde query, località trovate e riepilogo dei candidati.')
        self.btnResultDetails.setCheckable(True)
        self.btnResultDetails.setChecked(False)
        self.btnResultDetails.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.btnResultDetails.setArrowType(Qt.ArrowType.RightArrow)
        result_layout.addWidget(self.btnResultDetails)

        self.resultDetailsWidget = QWidget()
        details_form = QFormLayout(self.resultDetailsWidget)
        self.lblTriedQueries = QLabel('-')
        self.lblTriedQueries.setWordWrap(True)
        self.lblCandidates = QLabel('-')
        self.lblCandidates.setWordWrap(True)
        self.txtHabitatTop10 = QTextEdit()
        self.txtHabitatTop10.setReadOnly(True)
        self.txtHabitatTop10.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        self.txtHabitatTop10.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.txtHabitatTop10.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.txtHabitatTop10.setMinimumHeight(120)
        self.txtHabitatTop10.setMaximumHeight(220)
        self.txtHabitatTop10.setPlainText('-')
        details_form.addRow('Query provate', self.lblTriedQueries)
        details_form.addRow('Candidati', self.lblCandidates)
        details_form.addRow('Top 10 punti candidati', self.txtHabitatTop10)
        self.resultDetailsWidget.setVisible(False)
        result_layout.addWidget(self.resultDetailsWidget)

        def _toggle_result_details(checked):
            self.resultDetailsWidget.setVisible(bool(checked))
            self.btnResultDetails.setArrowType(Qt.ArrowType.DownArrow if checked else Qt.ArrowType.RightArrow)

        self.btnResultDetails.toggled.connect(_toggle_result_details)
        self.resultGroup = gb_result
        gb_result.setVisible(False)
        outer_layout.addWidget(gb_result)

        # ------------------------------------------------------------
        # CAMPI INPUT CORRENTI - spostati in fondo come riepilogo
        # ------------------------------------------------------------
        gb_input = QGroupBox('Campi input correnti')
        input_form = QFormLayout(gb_input)
        self.lblMapping = QLabel('Non configurati')
        self.lblMapping.setWordWrap(True)
        input_form.addRow(self.lblMapping)
        self.inputSummaryGroup = gb_input
        gb_input.setVisible(False)
        outer_layout.addWidget(gb_input)

        outer_layout.addStretch(1)

        # Layer names must not become the minimum width of the dock. The popup
        # still exposes their complete text; forms can put fields below labels.
        for combo in outer.findChildren(QComboBox):
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(12)
            combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            hint = combo.toolTip()
            combo.currentTextChanged.connect(
                lambda _text, widget=combo, help_text=hint: widget.setToolTip(
                    '\n'.join(part for part in (help_text, widget.currentText()) if part)))
            combo.setToolTip('\n'.join(part for part in (hint, combo.currentText()) if part))
        for form in outer.findChildren(QFormLayout):
            form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
            form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        for label in outer.findChildren(QLabel):
            if label.wordWrap():
                policy = label.sizePolicy()
                policy.setHorizontalPolicy(QSizePolicy.Policy.Ignored)
                label.setSizePolicy(policy)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(outer)
        self.setWidget(scroll)

    def set_search_area(self, area_name, custom_bbox=None, limit=True, auto_expand=True):
        controls = (self.cmbSearchArea, self.txtBbox, self.chkLimitSearchArea, self.chkAutoExpandSearchArea)
        states = [widget.blockSignals(True) for widget in controls]
        try:
            idx = self.cmbSearchArea.findText(area_name or SearchAreaService.DEFAULT_AREA)
            if idx < 0:
                idx = self.cmbSearchArea.findText(SearchAreaService.DEFAULT_AREA)
            self.cmbSearchArea.setCurrentIndex(idx)
            self.txtBbox.setText(str(custom_bbox or ''))
            self.update_search_area_bbox()
            self.chkLimitSearchArea.setChecked(bool(limit))
            self.chkAutoExpandSearchArea.setChecked(bool(auto_expand))
        finally:
            for widget, state in zip(controls, states):
                widget.blockSignals(state)

    def update_search_area_bbox(self):
        area = self.cmbSearchArea.currentText()
        custom = area == SearchAreaService.CUSTOM_AREA_NAME
        polygon = area == SearchAreaService.POLYGON_AREA_NAME
        for widget, visible in ((self.txtBbox, custom), (self.btnDrawSearchBox, custom),
                                (self.cmbSearchBoundaryLayer, polygon)):
            widget.setVisible(visible)
            label = self._search_area_form.labelForField(widget)
            if label is not None:
                label.setVisible(visible)
        self.chkAutoExpandSearchArea.setEnabled(not polygon)
        self.chkLimitSearchArea.setEnabled(not polygon)
        self.txtBbox.setEnabled(custom)


    def set_status(self, text):
        self.lblStatus.setText(text)
        self.lblOperationalStatus.setText(text)

    def set_candidate_preview(self, text=''):
        self.lblCandidatePreview.setText(text)
        self.lblCandidatePreview.setVisible(bool(text))

    def set_osm_trails_info(self, text):
        self.lblOsmTrailsInfo.setText(text or '')
        self.lblOsmTrailsInfo.setToolTip(text or '')
        self.lblOsmTrailsInfo.setVisible(bool(text))

    def set_mapping_summary(self, mapping_model):
        parts = []
        for label, value in [
            ('ID', mapping_model.record_id),
            ('Comune', mapping_model.municipality),
            ('Località', mapping_model.locality),
            ('Specie', mapping_model.scientific_name),
            ('Substrato', mapping_model.substrate),
            ('Roccia', mapping_model.rock_type),
            ('Albero', mapping_model.tree_type),
            ('Quota', mapping_model.elevation),
            ('Note', mapping_model.notes),
        ]:
            if value:
                parts.append(f'{label}: {value}')
        self.lblMapping.setText('\n'.join(parts) if parts else 'Non configurati')

    def set_found_place(self, text):
        self.lblFoundPlace.setText(text or '-')

    def set_match_type(self, text):
        self.lblMatchType.setText(text or '-')

    def set_tried_queries(self, items):
        if not items:
            self.lblTriedQueries.setText('-')
            return
        lines = []
        for ref_type, query in items[:6]:
            lines.append(f"[{ref_type}] {query}")
        self.lblTriedQueries.setText("\n".join(lines))

    def set_candidates(self, items):
        if not items:
            self.lblCandidates.setText('-')
            return
        self.lblCandidates.setText("\n".join(items[:3]))

    def set_group_lito_info(self, text):
        self.lblGroupLitoInfo.setText(text or '-')


    def set_habitat_suitability(self, text):
        self.lblHabitatSuitability.setText(text or '-')

    def set_habitat_top10(self, text):
        self.txtHabitatTop10.setPlainText(text or '-')


    def set_italic_profile(self, profile):
        if not profile:
            self.lblItalicTaxon.setText('-')
            self.lblItalicSubstrata.setText('-')
            self.lblItalicRock.setText('-')
            self.lblItalicTree.setText('-')
            self.lblItalicEcology.setPlainText('-')
            self.lblItalicUrl.setText('-')
            return
        self.lblItalicTaxon.setText(profile.get('scientific_name') or '-')
        self.lblItalicSubstrata.setText(', '.join(profile.get('substrata', []) or []) or '-')
        self.lblItalicRock.setText(profile.get('rock_type') or '-')
        self.lblItalicTree.setText(profile.get('tree_type') or '-')
        ecology_text = profile.get('ecology_traits') or profile.get('notes') or '-'
        diagnostic_lines = []
        diagnostic_lines.append('Input: ' + str(profile.get('original_name') or profile.get('queried_name') or '-'))
        diagnostic_lines.append('Normalizzato: ' + str(profile.get('normalized_name') or '-'))
        if profile.get('matched_name') or profile.get('accepted_name'):
            diagnostic_lines.append('Matched: ' + str(profile.get('matched_name') or '-'))
            diagnostic_lines.append('Accepted: ' + str(profile.get('accepted_name') or '-'))
            diagnostic_lines.append('Status: ' + str(profile.get('nomenclature_status') or '-'))
            diagnostic_lines.append('Taxon ID: ' + str(profile.get('taxon_id') or '-'))
        if profile.get('diagnostic'):
            diagnostic_lines.append('Diagnostica: ' + str(profile.get('diagnostic')))
        diag = profile.get('diagnostic_info') or {}
        if diag:
            ma = diag.get('match_attempts') or []
            ta = diag.get('taxonpage_attempts') or []
            diagnostic_lines.append('Match attempts: ' + str(len(ma)))
            for a in ma[:3]:
                diagnostic_lines.append(' - ' + ('OK' if a.get('ok') else 'NO') + ' ' + str(a.get('url'))[:120])
                if a.get('error'):
                    diagnostic_lines.append('   err: ' + str(a.get('error'))[:160])
            diagnostic_lines.append('Taxonpage attempts: ' + str(len(ta)))
            for a in ta[:5]:
                diagnostic_lines.append(' - ' + ('OK' if a.get('ok') else 'NO') + ' ' + str(a.get('method')) + ' ' + str(a.get('url'))[:120])
                if a.get('found_link'):
                    diagnostic_lines.append('   link: ' + str(a.get('found_link'))[:160])
                if a.get('error'):
                    diagnostic_lines.append('   err: ' + str(a.get('error'))[:160])
        if diagnostic_lines:
            ecology_text = ecology_text + "\n\n" + "\n".join(diagnostic_lines)
        self.lblItalicEcology.setPlainText(ecology_text)
        self.lblItalicUrl.setText(profile.get('taxon_url') or '-')


    def populate_dem_layer_list(self, layer_names):
        if not hasattr(self, "lstDemLayers") or self.lstDemLayers is None or sip.isdeleted(self.lstDemLayers):
            return
        checked = []
        for i in range(self.lstDemLayers.count()):
            item = self.lstDemLayers.item(i)
            if item and item.checkState() == Qt.CheckState.Checked:
                checked.append(item.text())
        ordered = [n for n in checked if n in layer_names]
        ordered += [n for n in layer_names if n not in ordered]
        self.lstDemLayers.blockSignals(True)
        self.lstDemLayers.clear()
        for name in ordered:
            item = QListWidgetItem(name)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsDragEnabled)
            item.setCheckState(Qt.CheckState.Checked if name in checked else Qt.CheckState.Unchecked)
            self.lstDemLayers.addItem(item)
        self.lstDemLayers.blockSignals(False)

    def populate_raster_combo(self, combo, layer_names):
        current = combo.currentText()
        combo.blockSignals(True)
        combo.clear()
        combo.addItem('')
        combo.addItems(layer_names)
        idx = combo.findText(current)
        if idx >= 0:
            combo.setCurrentIndex(idx)
        combo.blockSignals(False)

    def populate_layer_combos(self, layer_names):
        combos = [self.cmbGeologyLayer, self.cmbSoilLayer, self.cmbTreesLayer]
        for combo in combos:
            if combo is None or sip.isdeleted(combo):
                continue
            current = combo.currentText()
            current_id = combo.currentData()
            combo.blockSignals(True)
            combo.clear()
            combo.addItem('')
            for entry in layer_names:
                if isinstance(entry, (tuple, list)):
                    combo.addItem(entry[0], entry[1])
                else:
                    combo.addItem(entry)
            idx = combo.findData(current_id) if current_id else combo.findText(current)
            if idx >= 0:
                combo.setCurrentIndex(idx)
            combo.blockSignals(False)


    def populate_field_combo(self, combo, field_names):
        if combo is None or sip.isdeleted(combo):
            return
        current = combo.currentText()
        combo.blockSignals(True)
        combo.clear()
        combo.addItem('')
        combo.addItems(field_names)
        idx = combo.findText(current)
        if idx >= 0:
            combo.setCurrentIndex(idx)
        combo.blockSignals(False)
