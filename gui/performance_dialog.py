from ..core.qgis_compat import LayerType
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QCheckBox, QTableWidget,
    QTableWidgetItem, QFileDialog, QMessageBox, QGroupBox, QTextEdit
)
from qgis.core import Qgis, QgsProject
from ..services import diagnostics_service


ECOLOGICAL_PHASE_LABELS = {
    "ecologia_griglia": "Griglia iniziale",
    "ecologia_indice_sentieri": "Indice dei sentieri",
    "ecologia_campionamento_e_punteggi": "Campionamento e punteggi",
    "ecologia_raffinamento": "Raffinamento locale",
    "ecologia_graduatoria": "Graduatoria finale",
    "ecologia_incertezza": "Incertezza e stabilità",
    "ecologia_superficie": "Suitability Surface",
    "ecologia_layer_punti": "Layer dei punti",
}
SAMPLING_PHASE_LABELS = {
    "campionamento_dem_quota": "DEM — quota",
    "campionamento_dem_terreno": "DEM — pendenza ed esposizione",
    "campionamento_geologia": "Lettura geologia",
    "campionamento_suolo": "Lettura suolo",
    "campionamento_bosco": "Lettura bosco",
    "campionamento_distanza_bosco": "Distanza dal bosco",
    "campionamento_fitoclima": "Lettura fitoclima",
    "campionamento_distanza_sentieri": "Distanza dai sentieri",
    "campionamento_score_ecologico": "Score ecologico",
    "campionamento_gss": "GSS — punteggio finale",
}


class PerformanceDialog(QDialog):
    def __init__(self, iface, performance_service, parent=None):
        super().__init__(parent or iface.mainWindow())
        self.iface = iface
        self.service = performance_service
        self.setWindowTitle("GeoLichen — Performance e robustezza")
        self.resize(900, 620)

        layout = QVBoxLayout(self)
        intro = QLabel(
            "I tempi delle fasi sono compresi nel totale «Calcolo ecologico». "
            "Sotto «Campionamento e punteggi» trovi i tempi delle singole operazioni sulla griglia iniziale."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self.chkDiagnostics = QCheckBox("Registra dettagli diagnostici nel pannello Messaggi di log di QGIS")
        self.chkDiagnostics.setToolTip("Attiva i dettagli nella scheda GeoLichen del registro QGIS. Gli avvisi restano disponibili anche se disattivato.")
        self.chkDiagnostics.setChecked(diagnostics_service.enabled())
        self.chkDiagnostics.toggled.connect(diagnostics_service.set_enabled)
        layout.addWidget(self.chkDiagnostics)

        env_box = QGroupBox("Ambiente runtime")
        env_layout = QVBoxLayout(env_box)
        self.txtEnvironment = QTextEdit()
        self.txtEnvironment.setReadOnly(True)
        self.txtEnvironment.setMaximumHeight(120)
        env_layout.addWidget(self.txtEnvironment)
        layout.addWidget(env_box)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels([
            "Operazione", "Esecuzioni", "Errori", "Media (s)", "Min (s)", "Max (s)", "Ultima (s)"
        ])
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table, 1)

        self.lblProject = QLabel()
        self.lblProject.setWordWrap(True)
        layout.addWidget(self.lblProject)

        buttons = QHBoxLayout()
        btn_refresh = QPushButton("Aggiorna")
        btn_refresh.setToolTip('Aggiorna il riepilogo dei tempi di esecuzione e degli errori registrati.')
        btn_refresh.clicked.connect(self.refresh)
        buttons.addWidget(btn_refresh)
        btn_export = QPushButton("Esporta JSON")
        btn_export.setToolTip('Salva il report delle prestazioni in un file JSON.')
        btn_export.clicked.connect(self.export_json)
        buttons.addWidget(btn_export)
        btn_clear = QPushButton("Azzera registro")
        btn_clear.setToolTip('Cancella le misurazioni dal registro locale delle prestazioni.')
        btn_clear.clicked.connect(self.clear_records)
        buttons.addWidget(btn_clear)
        buttons.addStretch(1)
        btn_close = QPushButton("Chiudi")
        btn_close.setToolTip('Chiude la finestra delle prestazioni.')
        btn_close.clicked.connect(self.close)
        buttons.addWidget(btn_close)
        layout.addLayout(buttons)
        self.refresh()

    def _environment(self):
        qgis_version = Qgis.QGIS_VERSION
        return self.service.runtime_environment(qgis_version=qgis_version)

    def refresh(self):
        env = self._environment()
        self.txtEnvironment.setPlainText("\n".join(f"{k}: {v}" for k, v in env.items()))
        summary = self.service.summary()
        operations = {row["operation"]: row for row in summary.get("operations", ())}
        sampling = [operations.pop(name) for name in SAMPLING_PHASE_LABELS if name in operations]
        phases = []
        for operation in ECOLOGICAL_PHASE_LABELS:
            if operation in operations:
                phases.append(operations.pop(operation))
                if operation == "ecologia_campionamento_e_punteggi":
                    phases.extend(sampling)
        rows = []
        for operation, row in operations.items():
            rows.append(row)
            if operation == "calcolo_ecologico":
                rows.extend(phases)
        if "calcolo_ecologico" not in operations:
            rows.extend(phases)
        self.table.setRowCount(len(rows))
        for row_idx, row in enumerate(rows):
            operation = row["operation"]
            phase_label = ECOLOGICAL_PHASE_LABELS.get(operation)
            sampling_label = SAMPLING_PHASE_LABELS.get(operation)
            if sampling_label:
                label = f"        {sampling_label}"
            elif phase_label:
                label = f"    {phase_label}"
            elif operation == "calcolo_ecologico":
                label = "Calcolo ecologico"
            else:
                label = operation
            values = [
                label, row.get("runs", 0), row.get("failures", 0),
                f"{row.get('mean_s', 0.0):.3f}", f"{row.get('min_s', 0.0):.3f}",
                f"{row.get('max_s', 0.0):.3f}", f"{row.get('last_s', 0.0):.3f}",
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if col == 0 and sampling_label:
                    item.setToolTip("Tempo accumulato sulla griglia iniziale e già compreso in «Campionamento e punteggi».")
                if col > 0:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(row_idx, col, item)
        project = QgsProject.instance()
        layers = list(project.mapLayers().values())
        raster_count = sum(1 for layer in layers if layer.type() == LayerType.Raster)
        vector_count = sum(1 for layer in layers if layer.type() == LayerType.Vector)
        invalid = [layer.name() for layer in layers if not layer.isValid()]
        self.lblProject.setText(
            f"Progetto: {len(layers)} layer ({vector_count} vettoriali, {raster_count} raster). "
            + ("Layer non validi: " + ", ".join(invalid) if invalid else "Tutti i layer caricati risultano validi.")
        )
        self.table.resizeColumnsToContents()

    def export_json(self):
        path, _ = QFileDialog.getSaveFileName(self, "Esporta diagnostica", "GeoLichen_performance.json", "JSON (*.json)")
        if not path:
            return
        if not path.lower().endswith(".json"):
            path += ".json"
        try:
            self.service.export_json(path, extra=self._environment())
            QMessageBox.information(self, "GeoLichen", "Diagnostica esportata correttamente.")
        except Exception as exc:
            QMessageBox.critical(self, "GeoLichen", f"Esportazione non riuscita:\n{exc}")

    def clear_records(self):
        self.service.clear()
        self.refresh()
