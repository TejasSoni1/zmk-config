# Custom OLED status screens (see screens/ and tools/screens/).
if(CONFIG_CORNE_SCREENS)
  target_include_directories(app PRIVATE screens/src screens/generated)
  target_sources(app PRIVATE
    screens/src/cs_fb.c
    screens/src/cs_screen.c
    screens/src/cs_widgets.c
    screens/src/cs_clock.c
    screens/src/cs_clock_behavior.c
    screens/generated/cs_assets.c
  )
  if(NOT CONFIG_ZMK_SPLIT OR CONFIG_ZMK_SPLIT_ROLE_CENTRAL)
    target_sources(app PRIVATE screens/src/cs_left.c)
    target_sources_ifdef(CONFIG_CORNE_RAW_HID app PRIVATE screens/src/cs_raw_hid.c)
  else()
    target_sources(app PRIVATE screens/src/cs_right.c)
  endif()
endif()
