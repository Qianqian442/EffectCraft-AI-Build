cmake_minimum_required(VERSION 3.22)
project(ae_native_core VERSION 0.1.0 LANGUAGES C CXX)

option(AE_NATIVE_CORE_BUILD_TESTS "Build portable native-core tests" ON)

add_library(ae_native_core STATIC
    src/parameter_controller.cpp
    src/parameter_c_api.cpp
    src/curve_model.cpp
    src/timeline_model.cpp
    src/timeline_c_api.cpp
    src/animation_model.cpp
    third_party/absentmotion/easing.cpp
)
add_library(Ae::NativeCore ALIAS ae_native_core)

target_include_directories(ae_native_core PUBLIC include PRIVATE third_party/absentmotion)
target_compile_features(ae_native_core PUBLIC cxx_std_20)
target_compile_options(ae_native_core PRIVATE
    $<$<CXX_COMPILER_ID:Clang,GNU>:-Wall;-Wextra;-Wpedantic;-Werror>
)
set_target_properties(ae_native_core PROPERTIES
    POSITION_INDEPENDENT_CODE ON
    CXX_EXTENSIONS OFF
)

if(AE_NATIVE_CORE_BUILD_TESTS)
    enable_testing()

    add_executable(ae_parameter_core_tests tests/parameter_controller_test.cpp)
    target_link_libraries(ae_parameter_core_tests PRIVATE Ae::NativeCore)
    target_compile_features(ae_parameter_core_tests PRIVATE cxx_std_20)
    target_compile_options(ae_parameter_core_tests PRIVATE
        $<$<CXX_COMPILER_ID:Clang,GNU>:-Wall;-Wextra;-Wpedantic;-Werror>
    )
    add_test(NAME ae_parameter_core_tests COMMAND ae_parameter_core_tests)

    add_executable(ae_parameter_c_api_tests tests/parameter_c_api_test.c)
    target_link_libraries(ae_parameter_c_api_tests PRIVATE Ae::NativeCore)
    set_target_properties(ae_parameter_c_api_tests PROPERTIES
        C_STANDARD 11
        C_STANDARD_REQUIRED ON
        LINKER_LANGUAGE CXX
    )
    add_test(NAME ae_parameter_c_api_tests COMMAND ae_parameter_c_api_tests)

    add_executable(ae_timeline_curve_tests tests/timeline_curve_test.cpp)
    target_link_libraries(ae_timeline_curve_tests PRIVATE Ae::NativeCore)
    target_compile_features(ae_timeline_curve_tests PRIVATE cxx_std_20)
    target_compile_options(ae_timeline_curve_tests PRIVATE
        $<$<CXX_COMPILER_ID:Clang,GNU>:-Wall;-Wextra;-Wpedantic;-Werror>
    )
    add_test(NAME ae_timeline_curve_tests COMMAND ae_timeline_curve_tests)

    add_executable(ae_animation_model_tests tests/animation_model_test.cpp)
    target_link_libraries(ae_animation_model_tests PRIVATE Ae::NativeCore)
    target_compile_features(ae_animation_model_tests PRIVATE cxx_std_20)
    target_compile_options(ae_animation_model_tests PRIVATE
        $<$<CXX_COMPILER_ID:Clang,GNU>:-Wall;-Wextra;-Wpedantic;-Werror>
    )
    add_test(NAME ae_animation_model_tests COMMAND ae_animation_model_tests)
endif()
