cmake_minimum_required(VERSION 3.24)
project(shuffle_recomp VERSION 3.0.0 LANGUAGES C CXX)

# The project has its own desktop launcher. The framework's pre-game frontend and in-game
# Escape overlay stay disabled, so Escape never opens a hidden framework menu.
set(DREAMCOMP_FRONTEND OFF CACHE BOOL "Use the project launcher instead of dreamcomp frontend" FORCE)

set(DREAMCOMP_DIR "${CMAKE_CURRENT_SOURCE_DIR}/dreamcomp" CACHE PATH "dreamcomp checkout")
if(NOT EXISTS "${DREAMCOMP_DIR}/cmake/DreamcompPort.cmake")
  message(FATAL_ERROR "dreamcomp not found at ${DREAMCOMP_DIR}")
endif()

if(ANDROID AND NOT Vulkan_LIBRARY)
  file(GLOB _ndk_prebuilt "${CMAKE_ANDROID_NDK}/toolchains/llvm/prebuilt/*")
  if(_ndk_prebuilt)
    list(GET _ndk_prebuilt 0 _ndk_prebuilt)
    set(Vulkan_INCLUDE_DIR "${_ndk_prebuilt}/sysroot/usr/include" CACHE PATH "Android Vulkan headers")
    file(GLOB _vulkan_lib "${_ndk_prebuilt}/sysroot/usr/lib/*-linux-android*/${CMAKE_ANDROID_API}/libvulkan.so")
    if(_vulkan_lib)
      list(GET _vulkan_lib 0 _vulkan_lib)
      set(Vulkan_LIBRARY "${_vulkan_lib}" CACHE FILEPATH "Android Vulkan stub")
    endif()
  endif()
endif()

# CTest only walks subdirectories if testing is enabled at the top level.
if(DREAM_BUILD_TESTS)
  enable_testing()
endif()
add_subdirectory(${DREAMCOMP_DIR} dreamcomp)
add_subdirectory(game)

if(ANDROID)
  add_library(shuffle_disc SHARED android/native/disc_reader.cpp)
  target_compile_features(shuffle_disc PRIVATE cxx_std_20)
  target_link_libraries(shuffle_disc PRIVATE dream::runtime)
  target_link_options(shuffle_disc PRIVATE "-Wl,-z,max-page-size=16384")
endif()

if(DREAM_BUILD_TESTS)
  find_package(Python3 3.11 REQUIRED COMPONENTS Interpreter)
  add_test(NAME port.setup
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest scripts.test_setup
    WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}")
  set_tests_properties(port.setup PROPERTIES ENVIRONMENT "DCDISC_LIBCHDR=$<TARGET_FILE:chdr>")
  if(TARGET dream-translate)
    add_test(NAME port.incremental
      COMMAND "${Python3_EXECUTABLE}" -B "${CMAKE_CURRENT_SOURCE_DIR}/scripts/test_translation.py"
              "$<TARGET_FILE:dream-translate>")
  endif()
endif()
