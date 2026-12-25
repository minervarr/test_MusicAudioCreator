# test_MusicAudioCreator: tests, examples, oracles and measurement tools of NAVA (musicAudioCreator).
# The program (library `nava`, tool `nava`) lives in the SIBLING repository src_MusicAudioCreator and the documentation in
# doc_MusicAudioCreator. Nothing is nested; override the paths with the cache variables.
#
#   cmake -S test_MusicAudioCreator -B build -G Ninja && cmake --build build && ctest --test-dir build
cmake_minimum_required(VERSION 3.22)
project(musicAudioCreator_tests VERSION 0.1.0 LANGUAGES CXX)

set(MAC_SRC_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../src_MusicAudioCreator" CACHE PATH
    "Path of the NAVA program repository (src_MusicAudioCreator)")
set(MAC_DOC_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../doc_MusicAudioCreator" CACHE PATH
    "Path of the NAVA documentation repository (doc_MusicAudioCreator)")
get_filename_component(MAC_SRC_DIR "${MAC_SRC_DIR}" ABSOLUTE BASE_DIR "${CMAKE_BINARY_DIR}")
get_filename_component(MAC_DOC_DIR "${MAC_DOC_DIR}" ABSOLUTE BASE_DIR "${CMAKE_BINARY_DIR}")
if(NOT EXISTS "${MAC_SRC_DIR}/CMakeLists.txt" OR NOT EXISTS "${MAC_SRC_DIR}/include/nava")
  message(FATAL_ERROR
    "test_MusicAudioCreator: the program (src_MusicAudioCreator) was not found at '${MAC_SRC_DIR}'.\n"
    "Place src_MusicAudioCreator next to test_MusicAudioCreator, or pass -DMAC_SRC_DIR=/path/to/src_MusicAudioCreator.")
endif()
if(NOT EXISTS "${MAC_DOC_DIR}/docs")
  message(WARNING "test_MusicAudioCreator: doc_MusicAudioCreator not found at '${MAC_DOC_DIR}' (no test needs it; pass -DMAC_DOC_DIR=... if you have it).")
endif()

set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Debug CACHE STRING "Build type" FORCE)
endif()

# The program as a subproject: defines nava_preciso, nava_muro, nava_sin_precision and the INTERFACE library `nava`
# (as a subproject it builds only the libraries; the tool is added below with the same target name as in the original).
add_subdirectory("${MAC_SRC_DIR}" "${CMAKE_CURRENT_BINARY_DIR}/program")

add_executable(nava_tool "${MAC_SRC_DIR}/tools/nava/main.cc")
set_target_properties(nava_tool PROPERTIES OUTPUT_NAME nava)
target_link_libraries(nava_tool PRIVATE nava)

# Some tests write scratch files under NAVA_SOURCE_DIR/build (this directory, as in the monolith).
file(MAKE_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/build")

# Tests are plain assert() programs, no framework. Same list, target names and flags as the original.
# NAVA_SOURCE_DIR = this repository (tests/data, examples/); NAVA_SRC_DIR = the program sources (muro and fmath scan them).
enable_testing()
set(NAVA_TESTS muro instrumentos smoke rational parser render c_api examples synth dsd precision pcm_precise synth_dd reference reference_pcm sha256 brava fmath comunidad)
foreach(t IN LISTS NAVA_TESTS)
    add_executable(nava_${t}_test tests/${t}_test.cc)
    target_link_libraries(nava_${t}_test PRIVATE nava)
    target_compile_options(nava_${t}_test PRIVATE -Wall -Wextra -Wpedantic)
    target_compile_definitions(nava_${t}_test PRIVATE
        NAVA_SOURCE_DIR="${CMAKE_CURRENT_SOURCE_DIR}" NAVA_SRC_DIR="${MAC_SRC_DIR}")
    add_test(NAME nava_${t}_test COMMAND nava_${t}_test)
    set_tests_properties(nava_${t}_test PROPERTIES TIMEOUT 3600)
endforeach()
