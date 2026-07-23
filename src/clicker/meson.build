# Launcher script — @PYTHON@, @PKGDATADIR@, @APP_ID@ are substituted by meson
configure_file(
  input:        'clicker.in',
  output:       'clicker',
  configuration: conf,
  install:      true,
  install_dir:  get_option('bindir'),
  install_mode: 'rwxr-xr-x',
)

# const.py — baked-in install-time paths for use at runtime
const_py = configure_file(
  input:         'const.py.in',
  output:        'const.py',
  configuration: conf,
)

# Core Python sources
clicker_sources = files(
  '__init__.py',
  'application.py',
  'async_loop.py',
  'i18n.py',
  'io_worker.py',
  'logging_setup.py',
  'main.py',
  'window.py',
)
python.install_sources(clicker_sources + [const_py], subdir: 'clicker')

subdir('devices')
subdir('discovery')
subdir('pages')
