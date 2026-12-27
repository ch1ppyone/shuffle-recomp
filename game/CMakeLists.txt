configure_file(sonicshuffle.toml sonicshuffle.toml COPYONLY)
file(STRINGS "${CMAKE_CURRENT_SOURCE_DIR}/sonicshuffle.toml" profile REGEX "^region = ")
set(port "${PROJECT_SOURCE_DIR}/src/sonicshuffle.cpp")
if(profile MATCHES "Europe|Japan")
  set(region "${CMAKE_MATCH_0}")
  set(regions "${PROJECT_SOURCE_DIR}/regions")
  set(port "${regions}/port.cpp")
  set(SS_LANGUAGE_TABLES "" CACHE PATH "Optional private language headers")
  if(SS_LANGUAGE_TABLES)
    set(port "${regions}/${region}/sonicshuffle.cpp")
  endif()
endif()

dreamcomp_add_port(sonicshuffle
  TITLE "Sonic Shuffle"
  OUTPUT_NAME sonic-shuffle-recomp
  ICON "${PROJECT_SOURCE_DIR}/launcher/icons/icon-512.png"
  ICON_ICO "${PROJECT_SOURCE_DIR}/launcher/icons/SonicShuffleLauncher.ico"
  SOURCES "${port}")

if(region AND TARGET sonicshuffle_boot AND ANDROID)
  string(TOLOWER "${region}" library_name)
  set_target_properties(sonicshuffle_boot PROPERTIES OUTPUT_NAME "${library_name}")
endif()

if(region AND TARGET sonicshuffle_boot AND SS_LANGUAGE_TABLES)
  include("${regions}/Language.cmake")
endif()
