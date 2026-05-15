project(
  'clicker',
  version: '1.0.0',
  meson_version: '>= 1.0.0',
  license: 'GPL-3.0-or-later',
)

gnome  = import('gnome')
python = import('python').find_installation('python3', required: true)
i18n   = import('i18n')

application_id = 'land.rob.clicker'
pkgdatadir     = get_option('prefix') / get_option('datadir') / meson.project_name()
localedir      = get_option('prefix') / get_option('localedir')

# Use conf.set() (not set_quoted) because all .in files already wrap
# their @TOKEN@ references in their own quote characters.
conf = configuration_data()
conf.set('PYTHON',    python.full_path())
conf.set('APP_ID',    application_id)
conf.set('APP_NAME',  'Clicker')
conf.set('VERSION',   meson.project_version())
conf.set('PKGDATADIR', pkgdatadir)
conf.set('LOCALEDIR', localedir)

subdir('data')
subdir('src')
subdir('po')
subdir('tests')

gnome.post_install(
  glib_compile_schemas:    true,
  gtk_update_icon_cache:   true,
  update_desktop_database: true,
)
