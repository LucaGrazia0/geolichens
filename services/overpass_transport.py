"""Shared, identified QGIS transport for the two read-only Overpass clients."""
import json
import math
import time
from email.utils import parsedate_to_datetime
from threading import Lock, Timer
from urllib.parse import quote_plus

from qgis.PyQt.QtCore import QByteArray, QUrl, QCoreApplication, QThread, QEventLoop
from qgis.PyQt.QtNetwork import QNetworkReply, QNetworkRequest
from qgis.core import QgsBlockingNetworkRequest, QgsFeedback, QgsNetworkAccessManager

from ..core.enum_utils import enum_value
from .network_service import identified_request
from .diagnostics_service import log

_cooldown_until = {}
_busy_backoff = {}
_request_lock = Lock()
USER_AGENT = b'GeoLichen/15.6.45 (+https://github.com/LucaGrazia0/geolichens)'
NO_ERROR = QgsBlockingNetworkRequest.ErrorCode.NoError


def _retry_after(reply):
    """Honor both Retry-After formats without trusting arbitrary response text."""
    try:
        value = bytes(reply.rawHeader(b'Retry-After')).decode('ascii').strip()
        if value.isdigit():
            return int(value)
        return max(0, math.ceil(parsedate_to_datetime(value).timestamp() - time.time()))
    except (AttributeError, TypeError, ValueError, OverflowError, UnicodeError):
        return 0


def _defer_busy(endpoint, detail, reply=None):
    """Share non-blocking backoff across areas and both Overpass clients.

    Retry only on a later user action; never sleep/retry in the UI thread.
    A successful complete response resets the endpoint's consecutive failures.
    """
    previous = _busy_backoff.get(endpoint)
    count = min(5, previous[0] + 1) if previous else 1
    delay = max(min(900, 60 * 2 ** (count - 1)), _retry_after(reply))
    _busy_backoff[endpoint] = (count, time.monotonic() + delay, detail)
    return f'{detail} Server sospeso per {delay} s; puoi riprovare dopo la pausa.'


def download_overpass(query, endpoints, timeout_s, *, wait_timeout_s=None, feedback=None):
    """Allow one in-flight GeoLichen Overpass request across both clients."""
    if not _request_lock.acquire(blocking=False):
        return None, 'Una richiesta Overpass GeoLichen è già in corso; attendi che termini.', ''
    try:
        app = QCoreApplication.instance()
        if feedback is not None and app is not None and QThread.currentThread() == app.thread():
            # Only HTTP/JSON work runs in the worker. Geometry and layer creation
            # remain on the main thread; its event loop keeps Annulla responsive.
            class RequestThread(QThread):
                def run(self):
                    self.error = None
                    try:
                        self.result = _download_overpass(query, endpoints, timeout_s,
                            wait_timeout_s=wait_timeout_s, feedback=feedback)
                    except Exception as exc:
                        self.error = exc
            loop = QEventLoop()
            worker = RequestThread()
            worker.finished.connect(loop.quit)
            worker.start()
            if worker.isRunning():
                loop.exec()
            worker.wait()
            error = worker.error
            result = getattr(worker, 'result', None)
            worker.deleteLater()
            if error is not None:
                raise error
            return result
        return _download_overpass(query, endpoints, timeout_s, wait_timeout_s=wait_timeout_s, feedback=feedback)
    finally:
        _request_lock.release()


def _download_overpass(query, endpoints, timeout_s, *, wait_timeout_s=None, feedback=None):
    """Keep the server execution budget separate from the network deadline.

    The latter must also allow for queuing and response transfer. Existing
    short locality lookups retain their deadline unless explicitly overridden.
    Never return partial/error responses as datasets.
    """
    external_feedback = feedback is not None
    errors = []
    endpoint_used = ''
    wait_s = max(0.1, float(timeout_s) + 2.0 if wait_timeout_s is None else float(wait_timeout_s))
    body = QByteArray(('data=' + quote_plus(query)).encode('utf-8'))
    for endpoint in endpoints[:2]:
        endpoint_used = endpoint
        log('Overpass', 'Tentativo di download sentieri/geometrie', 'debug')
        if _cooldown_until.get(endpoint, 0) > time.monotonic():
            return None, 'Overpass temporaneamente sospeso: attendi prima di riprovare.', endpoint
        busy = _busy_backoff.get(endpoint)
        if busy and busy[1] > time.monotonic():
            remaining = max(1, math.ceil(busy[1] - time.monotonic()))
            errors.append(f'{busy[2]} Pausa progressiva: riprova tra {remaining} s ({endpoint}).')
            continue
        try:
            request = QNetworkRequest(QUrl(endpoint))
            request.setRawHeader(b'User-Agent', USER_AGENT)
            request.setRawHeader(b'Accept', b'application/json')
            # Let the total watchdog cancel first, avoiding a race between
            # Qt's inactivity abort and feedback cancellation diagnostics.
            request.setTransferTimeout(int(wait_s * 1000) + 1000)
            request.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader,
                              'application/x-www-form-urlencoded; charset=UTF-8')
            blocking = QgsBlockingNetworkRequest()
            # Transfer timeout only limits inactivity. Also impose a total
            # deadline so a stalled server cannot block QGIS indefinitely.
            feedback = feedback or QgsFeedback()
            deadline_expired = [False]
            def deadline():
                deadline_expired[0] = True
                feedback.cancel()
            if feedback.isCanceled():
                return None, 'Download Overpass annullato dall’utente.', endpoint
            started_request = time.monotonic()
            timer = Timer(wait_s, deadline)
            timer.daemon = True
            timer.start()
            try:
                with identified_request(request, USER_AGENT):
                    result = blocking.post(request, body, forceRefresh=True, feedback=feedback)
            finally:
                timer.cancel()
            if feedback.isCanceled():
                if external_feedback and not deadline_expired[0]:
                    return None, 'Download Overpass annullato dall’utente.', endpoint
                log('Overpass', f'Tempo limite di rete superato ({wait_s:g} s).')
                errors.append(_defer_busy(endpoint, f'Tempo limite Overpass superato ({wait_s:g} s) su {endpoint}'))
                continue
            reply = blocking.reply()
            status_value = (reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
                            if reply is not None else None)
            status = int(status_value) if status_value is not None else 0
            # Respect service refusal/rate limits without immediately changing hosts.
            if status in (406, 429):
                _cooldown_until[endpoint] = time.monotonic() + max(300 if status == 406 else 30,
                                                                 _retry_after(reply))
                return None, f'Overpass HTTP {status}: richiesta rifiutata o limite raggiunto; riprova più tardi.', endpoint
            if status >= 400:
                log('Overpass', f'HTTP {status}: il servizio ha rifiutato o non completato la richiesta.')
                detail = 'server occupato o temporaneamente non disponibile' if status in (502, 503, 504) else 'richiesta non riuscita'
                message = f'Overpass HTTP {status}: {detail} ({endpoint})'
                errors.append(_defer_busy(endpoint, message, reply) if status in (502, 503, 504) else message)
                continue
            # Some QGIS versions return NoError for the blocking call even
            # when its underlying reply timed out or was canceled.
            if reply is not None and reply.error() != QNetworkReply.NetworkError.NoError:
                if reply.error() == QNetworkReply.NetworkError.TimeoutError:
                    errors.append(_defer_busy(endpoint, f'Tempo limite Overpass superato ({wait_s:g} s) su {endpoint}'))
                elif reply.error() == QNetworkReply.NetworkError.OperationCanceledError:
                    elapsed = time.monotonic() - started_request
                    qgis_limit = QgsNetworkAccessManager.timeout() / 1000.0
                    detail = (f'Connessione Overpass interrotta da rete/QGIS dopo {elapsed:.1f} s '
                              f'(Operation canceled; attesa GeoLichen {wait_s:g} s, timeout QGIS {qgis_limit:g} s). '
                              'Nessun dato completo ricevuto; non significa assenza di sentieri.')
                    errors.append(_defer_busy(endpoint, detail))
                else:
                    errors.append(f'Errore di rete Overpass: {reply.errorString()} ({endpoint})')
                continue
            if enum_value(result) != enum_value(NO_ERROR):
                errors.append(blocking.errorMessage() or f'Errore richiesta {endpoint}')
                continue
            raw = bytes(reply.content()) if reply is not None else b''
            if not raw:
                errors.append(f'Risposta vuota da {endpoint}')
                continue
            if len(raw) > 50_000_000:
                errors.append('Risposta Overpass troppo grande: riduci l’area di interesse.')
                continue
            payload = json.loads(raw.decode('utf-8'))
            if not isinstance(payload, dict) or not isinstance(payload.get('elements'), list):
                errors.append(f'Risposta OSM non riconosciuta da {endpoint}')
                continue
            if payload.get('remark') or payload.get('error'):
                errors.append(f'Overpass: {payload.get("remark") or payload["error"]}')
                continue
            _busy_backoff.pop(endpoint, None)
            return payload, None, endpoint
        except Exception as exc:
            errors.append(f'{endpoint}: {exc}')
    return None, 'Download Overpass fallito: ' + ' | '.join(errors[-2:]), endpoint_used
