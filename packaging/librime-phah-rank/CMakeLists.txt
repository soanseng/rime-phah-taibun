project(rime-phah-rank)
cmake_minimum_required(VERSION 3.10)

aux_source_directory(src phah_rank_src)

add_library(rime-phah-rank-objs OBJECT ${phah_rank_src})
if(BUILD_SHARED_LIBS)
  set_target_properties(rime-phah-rank-objs
    PROPERTIES
    POSITION_INDEPENDENT_CODE ON)
endif()
# 矩陣運算靠編譯器向量化; 無 -ffast-math float 加總袂向量化
if(MSVC)
  target_compile_options(rime-phah-rank-objs PRIVATE /O2 /fp:fast /utf-8)
else()
  target_compile_options(rime-phah-rank-objs PRIVATE -O3 -ffast-math)
  if(EMSCRIPTEN)  # 網頁引擎: 無 SIMD 就逐个字節算
    target_compile_options(rime-phah-rank-objs PRIVATE -msimd128)
  endif()
endif()

set(plugin_name rime-phah-rank PARENT_SCOPE)
set(plugin_objs $<TARGET_OBJECTS:rime-phah-rank-objs> PARENT_SCOPE)
set(plugin_deps ${rime_library} PARENT_SCOPE)
set(plugin_modules "phah_rank" PARENT_SCOPE)
