# Instrument the boot program, TITLE and ENDING without modifying translator output.
find_package(Python3 3.11 REQUIRED COMPONENTS Interpreter)
if(region STREQUAL "Europe")
  set(table eu_labels.h)
  set(title 81)
  set(language SS_EU_LANGUAGE)
else()
  set(table jp_boot.inc)
  set(title 80)
  set(language SS_NTSC_LANGUAGE)
endif()
if(NOT EXISTS "${SS_LANGUAGE_TABLES}/${table}")
  message(FATAL_ERROR "Missing private ${region} language table: ${table}")
endif()

set(hooks "${regions}/${region}")
set(includes "${hooks};${regions};${SS_LANGUAGE_TABLES}")
set_property(SOURCE "${port}" APPEND PROPERTY INCLUDE_DIRECTORIES "${includes}")
set(boot "${DREAMCOMP_DIR}/engine/runtime/boot/boot_main.cpp")
set_property(SOURCE "${boot}" APPEND PROPERTY COMPILE_DEFINITIONS "${language}")
set_property(SOURCE "${boot}" APPEND PROPERTY INCLUDE_DIRECTORIES "${hooks}")
get_target_property(sources sonicshuffle_boot SOURCES)
foreach(unit sonicshuffle sonicshuffle_reloc_8c500000_${title} sonicshuffle_reloc_8c500000_8)
  set(original "${CMAKE_CURRENT_BINARY_DIR}/gen/${unit}.cpp")
  set(localized "${CMAKE_CURRENT_BINARY_DIR}/${unit}_localized.cpp")
  list(REMOVE_ITEM sources "${original}")
  list(APPEND sources "${localized}")
  add_custom_command(OUTPUT "${localized}"
    COMMAND "${Python3_EXECUTABLE}" -B "${regions}/localize.py" "${region}" "${original}" "${localized}"
    DEPENDS "${original}" "${regions}/localize.py" "${hooks}/menu.py" "${hooks}/font.py"
      "${regions}/credits_hook.py" "${regions}/regional_credits.h"
    VERBATIM)
  set_source_files_properties("${localized}" PROPERTIES COMPILE_OPTIONS "${DREAM_GAME_OPT_FLAG}"
    INCLUDE_DIRECTORIES "${includes};${CMAKE_CURRENT_BINARY_DIR}/gen")
endforeach()
set_property(TARGET sonicshuffle_boot PROPERTY SOURCES "${sources}")
