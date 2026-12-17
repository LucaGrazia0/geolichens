"""Stream a bounded public download through QGIS TLS/proxy configuration."""
import time

from qgis.PyQt.QtCore import QEventLoop, QTimer, QUrl
from qgis.PyQt.QtNetwork import QNetworkReply, QNetworkRequest
from qgis.core import QgsNetworkAccessManager


def download_file(url, path, cancelled, *, max_bytes, label, timeout=60):
    request = QNetworkRequest(QUrl(url))
    request.setRawHeader(b'User-Agent', b'GeoLichen QGIS plugin')
    request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                         QNetworkRequest.RedirectPolicy.SameOriginRedirectPolicy)
    reply = QgsNetworkAccessManager.instance().get(request)
    loop, timer = QEventLoop(), QTimer()
    started, received, failure = time.monotonic(), 0, []
    try:
        with open(path, 'wb') as stream:
            def abort(reason):
                if not failure:
                    failure.append(reason)
                    reply.abort()

            def drain():
                nonlocal received
                block = bytes(reply.readAll())
                received += len(block)
                if received > max_bytes:
                    abort('Risposta ' + label + ' troppo grande.')
                elif not failure:
                    try:
                        stream.write(block)
                    except OSError:
                        abort('Impossibile scrivere ' + label + ' sul disco.')

            def check():
                if cancelled():
                    abort('Download ' + label + ' annullato.')
                elif time.monotonic() - started > timeout:
                    abort(f'Tempo limite {label} superato ({timeout} s).')

            reply.readyRead.connect(drain)
            reply.finished.connect(loop.quit)
            timer.timeout.connect(check)
            timer.start(100)
            if not reply.isFinished():
                loop.exec()
            drain()
            status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            if cancelled():
                raise InterruptedError('Download ' + label + ' annullato.')
            if failure:
                raise OSError(failure[0])
            if status is None or int(status) != 200 or reply.error() != QNetworkReply.NetworkError.NoError:
                raise OSError(f'{label} non disponibile (HTTP {status or "—"}); verificare rete e certificato HTTPS.')
    finally:
        timer.stop()
        reply.deleteLater()
