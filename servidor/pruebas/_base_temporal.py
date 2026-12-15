"""Se importa PRIMERO en cada prueba: base de cuentas temporal, para no escribir en la base real
(servidor/datos/cuentas_local.db). Si la prueba ya puso WV_CUENTAS_DB, se respeta.
probar_nada_prohibido.py comprueba que ninguna prueba se lo olvide."""
import atexit, os, shutil, tempfile

if not os.environ.get('WV_CUENTAS_DB'):
    _dir = tempfile.mkdtemp(prefix='wv_prueba_')
    os.environ['WV_CUENTAS_DB'] = os.path.join(_dir, 'cuentas.db')
    atexit.register(shutil.rmtree, _dir, True)
