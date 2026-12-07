cmake_minimum_required(VERSION 3.16)
project(fd2_x86 CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE Release)
endif()

find_package(SDL2 REQUIRED)
include_directories(${SDL2_INCLUDE_DIRS})

add_library(fd2_dat src/dat.cpp)
target_include_directories(fd2_dat PUBLIC src)

add_library(fd2_render src/image.cpp)
target_include_directories(fd2_render PUBLIC src)

add_library(fd2_map src/map.cpp)
target_include_directories(fd2_map PUBLIC src)
target_link_libraries(fd2_map PUBLIC fd2_dat fd2_render)

add_library(fd2_sprite src/sprite.cpp)
target_include_directories(fd2_sprite PUBLIC src)
target_link_libraries(fd2_sprite PUBLIC fd2_render)

add_library(fd2_text src/text.cpp)
target_include_directories(fd2_text PUBLIC src)
target_link_libraries(fd2_text PUBLIC fd2_dat fd2_render)

# T3: DATO.DAT portrait decoder (FUN_0004ec66 RLE, 80x80 chunk 0).
add_library(fd2_dato src/dato.cpp)
target_include_directories(fd2_dato PUBLIC src)
target_link_libraries(fd2_dato PUBLIC fd2_dat fd2_render)

add_library(fd2_battle src/battle.cpp)
target_include_directories(fd2_battle PUBLIC src)
target_link_libraries(fd2_battle PUBLIC fd2_dat fd2_render fd2_map
                      fd2_sprite fd2_text)

add_library(fd2_save src/save.cpp)
target_include_directories(fd2_save PUBLIC src)

add_library(fd2_audio src/audio.cpp)
target_include_directories(fd2_audio PUBLIC src)
target_link_libraries(fd2_audio PUBLIC fd2_dat ${SDL2_LIBRARIES})

add_executable(fd2x86 src/main.cpp)
target_link_libraries(fd2x86 PRIVATE fd2_dat fd2_render fd2_map
                      fd2_sprite fd2_text fd2_dato fd2_battle fd2_audio ${SDL2_LIBRARIES})

add_executable(dat-inspect tools/dat-inspect.cpp)
target_link_libraries(dat-inspect PRIVATE fd2_dat)

add_executable(f6-text-test tools/f6-text-test.cpp)
target_link_libraries(f6-text-test PRIVATE fd2_dat fd2_render fd2_text)

add_executable(f9-save-test tools/f9-save-test.cpp)
target_link_libraries(f9-save-test PRIVATE fd2_save)
