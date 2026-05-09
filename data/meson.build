# Desktop file
desktop_file = i18n.merge_file(
  input:  'land.rob.clicker.desktop.in',
  output: 'land.rob.clicker.desktop',
  type:   'desktop',
  po_dir: '../po',
  install: true,
  install_dir: get_option('datadir') / 'applications',
)

desktop_utils = find_program('desktop-file-validate', required: false)
if desktop_utils.found()
  test('Validate desktop file', desktop_utils, args: [desktop_file])
endif

# Appstream metainfo
appstream_file = i18n.merge_file(
  input:  'land.rob.clicker.metainfo.xml.in',
  output: 'land.rob.clicker.metainfo.xml',
  po_dir: '../po',
  install: true,
  install_dir: get_option('datadir') / 'metainfo',
)

appstream_util = find_program('appstream-util', required: false)
if appstream_util.found()
  test('Validate metainfo', appstream_util, args: ['validate-relax', '--nonet', appstream_file])
endif

# GSettings schema
install_data(
  'land.rob.clicker.gschema.xml',
  install_dir: get_option('datadir') / 'glib-2.0' / 'schemas',
)

compile_schemas = find_program('glib-compile-schemas', required: false)
if compile_schemas.found()
  test(
    'Validate schema',
    compile_schemas,
    args: ['--strict', '--dry-run', meson.current_source_dir()],
  )
endif

# Icons
install_data(
  'icons/hicolor/scalable/apps/land.rob.clicker.svg',
  install_dir: get_option('datadir') / 'icons' / 'hicolor' / 'scalable' / 'apps',
)
install_data(
  'icons/hicolor/symbolic/apps/land.rob.clicker-symbolic.svg',
  install_dir: get_option('datadir') / 'icons' / 'hicolor' / 'symbolic' / 'apps',
)

# UI files (Blueprint -> .ui -> GResource bundle)
subdir('ui')
