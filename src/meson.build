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
configure_file(
  input:         'const.py.in',
  output:        'const.py',
  configuration: conf,
)

# Core Python sources
clicker_sources = files(
  '__init__.py',
  'application.py',
  'async_loop.py',
  'debug.py',
  'main.py',
  'window.py',
)
install_data(clicker_sources, install_dir: pkgdatadir / 'clicker')

# Generated const.py lives in the build dir; install it alongside the rest
install_data(
  meson.current_build_dir() / 'const.py',
  install_dir: pkgdatadir / 'clicker',
)

subdir('devices')
subdir('discovery')
subdir('pages')
