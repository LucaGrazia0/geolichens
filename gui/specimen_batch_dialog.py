"""Run one prepared specimen at a time and keep state in its GeoPackage."""
from qgis.PyQt import sip
from qgis.PyQt.QtCore import QTimer
from qgis.PyQt.QtWidgets import QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout
from qgis.core import QgsProject

from ..services.specimen_batch_service import DISCARDED_DETAIL, RETRY, batch_queue_status, is_work_table, save_result
from ..services.specimen_table_service import DONE, FAILED, READY, REVIEW, stored_input_fields


class SpecimenBatchDialog(QDialog):
    def __init__(self, controller, layer, parent=None):
        super().__init__(parent)
        self.controller = controller
        self.layer_id = layer.id()
        self.pending = []
        self.running = False
        self.stop_requested = False
        self.pause_requested = False
        self.queue_options = None
        self.manual_requested = False
        self.manual_record = None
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
        self.queue_summary = QLabel()
        self.queue_summary.setWordWrap(True)
        self.queue_summary.hide()
        layout.addWidget(self.queue_summary)
        self.retry = QCheckBox('Riprova i campioni rimasti da verificare')
        self.retry.setToolTip(
            'Include i tentativi precedenti e i campioni senza esito. '
            'Le righe con avvisi di importazione o risultati scartati richiedono una verifica manuale.')
        self.retry.setChecked(True)
        self.scope = QComboBox()
        self.scope.addItem('Dalla riga selezionata in poi', 'from_selected')
        self.scope.addItem('Solo le righe selezionate', 'selected_only')
        self.scope.addItem('Tutta la tabella', 'all')
        self.scope.setToolTip(
            'Segue l’ordine dei campioni nella preparazione. Se manca una selezione, parte dall’inizio.')
        scope_form = QFormLayout()
        scope_form.addRow('Campioni da elaborare', self.scope)
        layout.addLayout(scope_form)
        self.review_localities = QCheckBox('Chiedi conferma per le località dubbie')
        self.review_localities.setToolTip(
            'Mostra i candidati prima del calcolo. Puoi cercare il luogo online dal selettore.')
        self.preview = QCheckBox('Mostra ogni risultato per 5 secondi prima di salvarlo')
        self.preview.setChecked(True)
        for option in (self.retry, self.review_localities, self.preview):
            layout.addWidget(option)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        self.start = QPushButton('Avvia / Riprendi')
        self.pause = QPushButton('Pausa dopo il campione')
        self.stop = QPushButton('Stop sequenza')
        self.stop.setToolTip('Interrompe l’analisi corrente e conserva i risultati già salvati.')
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
        self.stop.setEnabled(running or self.manual_requested)
        self.discard.setEnabled(running and self.held is not None)
        for option in (self.retry, self.scope, self.review_localities, self.preview):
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
        scope, retry_enabled = options = (self.scope.currentData(), self.retry.isChecked())
        resume_paused = self.pause_requested and self.pending and self.queue_options == options
        if not (self.manual_requested or resume_paused):
            selected = list(layer.getSelectedFeatures()) if scope != 'all' else []
            if scope == 'selected_only' and not selected:
                self.queue_summary.hide()
                self.status.setText('Seleziona almeno una riga nella tabella.')
                return
            first = (min((str(row['gl_id']), row.id()) for row in selected)
                     if scope == 'from_selected' and selected else None)
            features = selected if scope == 'selected_only' else layer.getFeatures()
            self.pending = []
            counts = dict.fromkeys((READY, RETRY, REVIEW, DONE), 0)
            for feature in features:
                record = (str(feature['gl_id']), feature.id())
                if first is not None and record < first:
                    continue
                state = batch_queue_status(feature)
                counts[state] += 1
                if state == READY or (retry_enabled and state == RETRY):
                    self.pending.append(record)
            self.pending.sort(reverse=True)
            self.completed, self.total = 0, len(self.pending)
            self.queue_options = options
            can_retry = counts[RETRY] if not retry_enabled else 0
            summary = (f'{sum(counts.values())} righe considerate · {self.total} in coda · '
                       f'{counts[DONE]} con coordinate · {counts[REVIEW]} da verificare manualmente')
            if can_retry:
                summary += f' · {can_retry} da riprovare'
            self.queue_summary.setText(summary)
            self.queue_summary.show()
            if not self.pending:
                if can_retry:
                    count = ('1 campione da riesaminare' if can_retry == 1
                             else f'{can_retry} campioni da riesaminare')
                    self.status.setText(
                        f'{count} nelle righe scelte. Attiva «{self.retry.text()}».')
                elif first is not None:
                    self.status.setText(f'Nessun campione in coda da {first[0]} in poi. Puoi scegliere una riga precedente.')
                else:
                    self.status.setText('Nessun campione in coda nelle righe scelte.')
                return
        self.stop_requested = self.pause_requested = False
        self.manual_requested = False
        self.manual_record = None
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
        self.pause_requested = False
        if not self.running:
            self.manual_requested = False
            self.manual_record = None
            self._set_running(False)
            self.status.setText(f'Interruzione · {self.completed}/{self.total} righe elaborate.')
            return
        self.status.setText('Interruzione richiesta. Il campione corrente resta in coda.')
        if self.held is not None:
            self._clear_review()
            self.controller._clear_confirmed_visuals()
            self._next()
            return
        feedback = getattr(self.controller, '_online_area_feedback', None)
        if feedback is not None:
            feedback.cancel()

    def request_manual(self):
        self.manual_requested = True
        self.pause_requested = True

    def continue_with_manual_area(self, layer, feature):
        record = (str(feature['gl_id']), feature.id()) if layer is not None and layer.id() == self.layer_id else None
        if self.running or not self.manual_requested or record is None or record != self.manual_record:
            return False
        self.stop_requested = self.pause_requested = self.manual_requested = False
        self.manual_record = None
        self.completed -= 1
        self._set_running(True)
        self.show()
        self.status.setText(f'{record[0]} · Calcolo del punto più probabile nell’area manuale…')
        self._process_record(layer, feature, manual_area=True)
        return True

    def manual_point_saved(self, layer, feature):
        if (self.manual_requested and layer.id() == self.layer_id and not layer.isEditable()
                and self.manual_record == (str(feature['gl_id']), feature.id())):
            self.show()
            QTimer.singleShot(0, self._start)

    def _clear_review(self):
        self.review_timer.stop()
        self.held = None
        self.discard.setEnabled(False)

    def _discard(self):
        if self.held is None:
            return
        self.pause_requested = True
        self.controller._clear_confirmed_visuals()
        self._finish_review({'gl_stato': REVIEW, 'gl_dettaglio': DISCARDED_DETAIL})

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
        if self.running or self.manual_requested:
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
        _, retry_enabled = self.queue_options
        eligible = (READY, RETRY) if retry_enabled else (READY,)
        if (not feature.isValid() or str(feature['gl_id']) != record_id
                or batch_queue_status(feature) not in eligible):
            self._set_running(False)
            self.status.setText('La tabella è cambiata. Premi Riprendi per rileggere la coda.')
            return
        locality_field = stored_input_fields(layer)['locality']
        self.status.setText(f'{self.completed + 1}/{self.total} · {record_id} · {feature[locality_field]}')
        self._process_record(layer, feature)

    def _process_record(self, layer, feature, *, manual_area=False):
        record_id, feature_id = str(feature['gl_id']), feature.id()
        try:
            if manual_area:
                values = self.controller._run_specimen_batch_record(layer, feature_id, manual_area=True)
            else:
                values = self.controller._run_specimen_batch_record(layer, feature_id)
        except InterruptedError:
            self.stop_requested = True
            values = None
        except Exception as exc:
            values = {'gl_stato': FAILED, 'gl_dettaglio': str(exc)}
        if sip.isdeleted(self):
            return
        if manual_area and (values is None or values['gl_stato'] != DONE):
            self.manual_requested = True
            self.manual_record = (record_id, feature_id)
            self.completed += 1
            self._set_running(False)
            detail = values['gl_dettaglio'] if values else 'Calcolo interrotto.'
            self.status.setText(f'{record_id} · Sequenza in pausa')
            self.controller.dock.set_status(f'{detail} Puoi correggere l’area manuale e riprovare.')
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
            if self.manual_requested:
                self.manual_record = (record_id, feature_id)
                self._set_running(False)
                self.status.setText(f'{record_id} · Georeferenziazione manuale · {self.completed}/{self.total} righe elaborate.')
                self.controller._show_manual_tools_for_batch()
                return
        QTimer.singleShot(0, self._next)
