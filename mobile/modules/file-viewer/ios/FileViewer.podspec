Pod::Spec.new do |s|
  s.name           = 'FileViewer'
  s.version        = '1.0.0'
  s.summary        = 'Presents a downloaded file in QuickLook (task-647).'
  s.description    = 'The system viewer for a file the user imported: documents, images and texts open in QLPreviewController, inside the app.'
  s.author         = ''
  s.homepage       = 'https://docs.expo.dev/modules/'
  s.platforms      = { :ios => '15.1' }
  s.source         = { git: '' }
  s.static_framework = true

  s.dependency 'ExpoModulesCore'

  s.pod_target_xcconfig = {
    'DEFINES_MODULE' => 'YES',
  }

  s.source_files = "**/*.{h,m,mm,swift}"
end
