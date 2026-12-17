from qgis.PyQt.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QPushButton, QVBoxLayout
from ..models.input_mapping_model import InputMappingModel
from ..services.field_mapper_service import FieldMapperService
from ..services.herbarium_transcription_service import is_transcription


class FieldMappingDialog(QDialog):
    def __init__(self, field_names, parent=None, mapping=None, *, prepare=False):
        super().__init__(parent)
        self.setWindowTitle("Configura campi input")
        self.field_names = list(field_names)
        self.mapper = FieldMapperService()
        self.suggested = mapping if mapping is not None else self.mapper.suggest_mapping(self.field_names)
        self.combos = {}
        self.prepare = prepare
        self.transcription = is_transcription(self.field_names)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        layout.addWidget(QLabel("Seleziona i campi da usare. Record ID è facoltativo."))

        specs = [
            ("record_id", "Record ID (facoltativo)"),
            ("municipality", "Comune"),
            ("locality", "Località"),
            ("scientific_name", "Specie / Taxon"),
            ("substrate", "Tipo di substrato (facoltativo)"),
            ("rock_type", "Tipo di roccia (facoltativo)"),
            ("tree_type", "Tipo di albero (facoltativo)"),
            ("elevation", "Quota (facoltativo)"),
            ("notes", "Note (facoltativo)"),
        ]
        self.labels = dict(specs)

        for key, label in specs:
            combo = QComboBox()
            combo.addItem("", "")
            for f in self.field_names:
                combo.addItem(f, f)
            suggested = getattr(self.suggested, key)
            if suggested:
                idx = combo.findData(suggested)
                if idx >= 0:
                    combo.setCurrentIndex(idx)
            self.combos[key] = combo
            form.addRow(label, combo)

        if prepare:
            self.setWindowTitle("Prepara tabella campioni · Campi")
            self.label_combo = QComboBox()
            self.label_combo.addItem("Rileva il testo in tutte le colonne", "")
            for field in self.field_names:
                self.label_combo.addItem(field, field)
                if field.casefold() in ('cartellino', 'testo cartellino', 'verbatimlabel',
                                        'trascrizione', 'transcription', 'full text', 'label'):
                    self.label_combo.setCurrentIndex(self.label_combo.count() - 1)
            form.addRow("Colonna del cartellino (facoltativa)", self.label_combo)

        layout.addLayout(form)
        if prepare:
            text = ("Foglio di trascrizione riconosciuto. Le associazioni sono facoltative: "
                    if self.transcription else "Le associazioni sono facoltative: ")
            hint = QLabel(text + "GeoLichen cerca le informazioni anche dentro le celle con testo misto.")
            hint.setWordWrap(True)
            layout.addWidget(hint)
            self.restore_button = QPushButton("Ripristina abbinamenti suggeriti", self)
            self.restore_button.clicked.connect(self._restore_preparation_mapping)
            layout.addWidget(self.restore_button)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setToolTip('Applica l’associazione dei campi della tabella.')
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setToolTip('Annulla questo passaggio senza confermare i dati.')
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _restore_preparation_mapping(self):
        suggested = self.mapper.suggest_mapping(self.field_names)
        for key, combo in self.combos.items():
            combo.setCurrentIndex(max(0, combo.findData(getattr(suggested, key))))
        self.label_combo.setCurrentIndex(0)

    def get_mapping(self):
        model = InputMappingModel()
        for key, combo in self.combos.items():
            setattr(model, key, combo.currentData() or None)
        return model
