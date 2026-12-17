"""Review exactly which temporary downloads can be removed."""
from qgis.PyQt.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QLabel, QVBoxLayout


def format_bytes(size):
    for unit, scale in (('GB', 1_000_000_000), ('MB', 1_000_000), ('kB', 1000)):
        if size >= scale:
            return f'{size / scale:.1f} {unit}'
    return f'{size} byte'


class CacheCleanupDialog(QDialog):
    def __init__(self, plan, parent=None):
        super().__init__(parent)
        self.setWindowTitle('GeoLichen — Svuota cache')
        self.setMinimumWidth(420)
        self.plan = plan
        layout = QVBoxLayout(self)
        intro = QLabel('Elimina le risposte scaricate da Photon, OSM e ITALIC. '
                       'Le prossime ricerche potranno richiedere nuovi download e più tempo.')
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self.includeDatasets = QCheckBox('Includi DEM e carte automatici non in uso')
        self.includeDatasets.setChecked(False)
        self.includeDatasets.setToolTip('Sono esclusi i file caricati nel progetto e le aree manuali conservate. '
                                        'Gli altri progetti che usano questi archivi automatici potrebbero richiederne il download.')
        layout.addWidget(self.includeDatasets)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        protected = QLabel('Restano protetti i file usati dal progetto corrente, le aree salvate manualmente, '
                           'le località confermate, gli indici ITALIC, le impostazioni e i dati di lavoro.')
        protected.setWordWrap(True)
        layout.addWidget(protected)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.clearButton = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.clearButton.setText('Svuota cache selezionata')
        self.clearButton.setToolTip('Rimuove soltanto i file elencati che non sono cambiati dopo questa anteprima.')
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText('Annulla')
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setDefault(True)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.includeDatasets.toggled.connect(self._update)
        self._update()

    def selected_entries(self):
        return [item for item in self.plan['entries'] if not item.dataset or self.includeDatasets.isChecked()]

    def _update(self):
        entries = self.selected_entries()
        groups = {}
        for item in entries:
            count, size = groups.get(item.group, (0, 0))
            groups[item.group] = (count + 1, size + item.size)
        lines = [f'{name}: {count} file, {format_bytes(size)}' for name, (count, size) in groups.items()]
        lines.append(f'Totale selezionato: {len(entries)} file, {format_bytes(sum(x.size for x in entries))}.')
        lines.append(f'File protetti nella cache: {len(self.plan["protected"])}.')
        if self.plan['errors']:
            lines.append('Alcune cartelle non sono leggibili e saranno conservate.')
        self.summary.setText('\n'.join(lines))
        self.clearButton.setEnabled(bool(entries))
