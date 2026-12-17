"""Run one prepared specimen at a time and keep state in its GeoPackage."""
from qgis.PyQt import sip
from qgis.PyQt.QtCore import QTimer
from qgis.PyQt.QtWidgets import QCheckBox, QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout
from qgis.core import QgsProject

from ..services.specimen_batch_service import is_work_table, needs_processing, save_result
from ..services.specimen_table_service import DONE, FAILED, REVIEW, stored_input_fields


class SpecimenBatchDialog(QDialog):
    def __init__(self, controller, layer, parent=None):
        super().__init__(parent)
        self.controller = controller
        self.layer_id = layer.id()
        self.pending = []
        self.running = False
        self.stop_requested = False
        self.pause_requested = False
        self.completed = 0
        self.total = 0
        self.held = None
        self.seconds_left = 0
        self.review_timer = QTimer(self)
        self.review_timer.setInterval(1000)
        self.review_timer.timeout.connect(self._tick_review)
        self.setWindowTitle('GeoLichen · Punto più probabile in sequenza')
        self.resize(555, 230)
        layout = QVBoxLayout(self)
        self.info = QLabel(
            'Calcola il punto di rank 1 e salva il risultato nel GeoPackage. '
            'Il servizio Photon pubblico viene usato tramite archivio e cache. '
            'Le righe da verificare restano nella tabella.')
        self.info.setWordWrap(True)
        layout.addWidget(self.info)
        self.status = QLabel(layer.name())
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.retry = QCheckBox('Riprova le località che la coda precedente non ha risolto')
        self.retry.setChecked(True)
        self.selected_only = QCheckBox('Solo le righe selezionate')
        self.review_localities = QCheckBox('Chiedi conferma per le località dubbie')
        self.review_localities.setToolTip(
            'Mostra i candidati prima del calcolo. Puoi cercare il luogo online dal selettore.')
        self.preview = QCheckBox('Mostra ogni risultato per 5 secondi prima di salvarlo')
        self.preview.setChecked(True)
        for option in (self.retry, self.selected_only, self.review_localities, self.preview):
            layout.addWidget(option)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        self.start = QPushButton('Avvia / Riprendi')
        self.pause = QPushButton('Pausa dopo il campione')
        self.stop = QPushButton('Interrompi il campione')
        self.discard = QPushButton('Scarta risultato')
        for widget, slot in ((self.start, self._start), (self.pause, self._pause),
                             (self.stop, self._stop), (self.discard, self._discard)):
            buttons.addWidget(widget)
            widget.clicked.connect(slot)
        self._set_running(False)

    def _set_running(self, running):
        self.running = running
        self.start.setEnabled(not running)
        self.pause.setEnabled(running)
        self.stop.setEnabled(running)
        self.discard.setEnabled(running and self.held is not None)
        for option in (self.retry, self.selected_only, self.review_localities, self.preview):
            option.setEnabled(not running)

    def _start(self):
        if self.running:
            return
        layer = QgsProject.instance().mapLayer(self.layer_id)
        if not is_work_table(layer) or layer.isEditable():
            self.status.setText('Apri il GeoPackage nel progetto e chiudi la modalità modifica.')
            return
        if not self.controller._require_environment_fields():
            return
        if self.selected_only.isChecked() and not layer.selectedFeatureCount():
            self.status.setText('Seleziona almeno una riga nella tabella.')
            return
        features = layer.getSelectedFeatures() if self.selected_only.isChecked() else layer.getFeatures()
        self.pending = [(str(feature['gl_id']), feature.id()) for feature in features
                        if needs_processing(feature, self.retry.isChecked())]
        self.pending.sort(reverse=True)
        self.completed, self.total = 0, len(self.pending)
        self.stop_requested = self.pause_requested = False
        self._set_running(True)
        QTimer.singleShot(0, self._next)

    def _pause(self):
        self.pause_requested = True
        if self.held is not None:
            self._finish_review()
            return
        self.status.setText('Pausa richiesta. Il campione corrente viene completato.')

    def _stop(self):
        self.stop_requested = True
        self.status.setText('Interruzione richiesta. Il campione corrente resta in coda.')
        if self.held is not None:
            self._clear_review()
            self.controller._clear_confirmed_visuals()
            self._next()
            return
        feedback = getattr(self.controller, '_online_area_feedback', None)
        if feedback is not None:
            feedback.cancel()

    def _clear_review(self):
        self.review_timer.stop()
        self.held = None
        self.discard.setEnabled(False)

    def _discard(self):
        if self.held is None:
            return
        self.pause_requested = True
        self.controller._clear_confirmed_visuals()
        self._finish_review({'gl_stato': REVIEW, 'gl_dettaglio': 'Risultato scartato dall’operatore.'})

    def _tick_review(self):
        if not self.running or self.stop_requested or self.held is None:
            self._clear_review()
            return
        self.seconds_left -= 1
        if self.seconds_left <= 0:
            self._finish_review()
        else:
            self._review_status()

    def _review_status(self):
        record_id, _, _, values = self.held
        place = values.get('gl_localita_esito') or record_id
        self.status.setText(f'{record_id} · {place} · Rank 1 · Salvataggio tra {self.seconds_left} s')

    def _finish_review(self, replacement=None):
        record_id, feature_id, attributes, values = self.held
        self._clear_review()
        if self._save(record_id, feature_id, attributes, replacement if replacement is not None else values):
            self._next()

    def _save(self, record_id, feature_id, attributes, values):
        try:
            layer = QgsProject.instance().mapLayer(self.layer_id)
            if not is_work_table(layer) or layer.isEditable():
                raise ValueError('La tabella è stata spostata o è in modifica.')
            feature = layer.getFeature(feature_id)
            if (not feature.isValid() or str(feature['gl_id']) != record_id or feature.attributes() != attributes):
                raise ValueError('Il campione è cambiato. Premi Riprendi per rileggerlo.')
            save_result(layer, feature_id, values)
            self.completed += 1
        except Exception as exc:
            self._set_running(False)
            self.status.setText(f'Coda in pausa. {exc}')
            return False
        return True

    def reject(self):
        if self.running:
            self._stop()
            return
        super().reject()

    def _next(self):
        if sip.isdeleted(self) or not self.running:
            return
        if self.stop_requested or self.pause_requested or not self.pending:
            self._set_running(False)
            action = 'Interruzione' if self.stop_requested else 'Pausa' if self.pause_requested else 'Fine'
            self.status.setText(f'{action} · {self.completed}/{self.total} righe elaborate.')
            return
        layer = QgsProject.instance().mapLayer(self.layer_id)
        if not is_work_table(layer) or layer.isEditable():
            self._set_running(False)
            self.status.setText('Tabella di lavoro spostata o in modifica. La coda è in pausa.')
            return
        record_id, feature_id = self.pending.pop()
        feature = layer.getFeature(feature_id)
        if (not feature.isValid() or str(feature['gl_id']) != record_id
                or not needs_processing(feature, self.retry.isChecked())):
            self._set_running(False)
            self.status.setText('La tabella è cambiata. Premi Riprendi per rileggere la coda.')
            return
        locality_field = stored_input_fields(layer)['locality']
        self.status.setText(f'{self.completed + 1}/{self.total} · {record_id} · {feature[locality_field]}')
        try:
            values = self.controller._run_specimen_batch_record(layer, feature_id)
        except InterruptedError:
            self.stop_requested = True
            values = None
        except Exception as exc:
            values = {'gl_stato': FAILED, 'gl_dettaglio': str(exc)}
        if sip.isdeleted(self):
            return
        if values is not None and not self.stop_requested:
            attributes = feature.attributes()
            if values['gl_stato'] == DONE and self.preview.isChecked() and not self.pause_requested:
                self.held = (record_id, feature_id, attributes, values)
                self.seconds_left = 5
                self.discard.setEnabled(True)
                self._review_status()
                self.review_timer.start()
                try:
                    self.controller._show_batch_candidate(values)
                except (ValueError, RuntimeError):
                    self.status.setText(f'{record_id} · Rank 1 · Anteprima della mappa non disponibile')
                return
            if not self._save(record_id, feature_id, attributes, values):
                return
        QTimer.singleShot(0, self._next)
