cmake_minimum_required(VERSION 3.22)
project(ae_native_core VERSION 0.1.0 LANGUAGES CXX)

option(AE_NATIVE_CORE_BUILD_TESTS "Build portable native-core tests" ON)

add_library(ae_parameter_core STATIC src/parameter_controller.cpp)
add_library(Ae::ParameterCore ALIAS ae_parameter_core)

target_include_directories(ae_parameter_core PUBLIC include)
target_compile_features(ae_parameter_core PUBLIC cxx_std_20)
target_compile_options(ae_parameter_core PRIVATE
    $<$<CXX_COMPILER_ID:Clang,GNU>:-Wall;-Wextra;-Wpedantic;-Werror>
)
set_target_properties(ae_parameter_core PROPERTIES
    POSITION_INDEPENDENT_CODE ON
    CXX_EXTENSIONS OFF
)

if(AE_NATIVE_CORE_BUILD_TESTS)
    enable_testing()
    add_executable(ae_parameter_core_tests tests/parameter_controller_test.cpp)
    target_link_libraries(ae_parameter_core_tests PRIVATE Ae::ParameterCore)
    target_compile_features(ae_parameter_core_tests PRIVATE cxx_std_20)
    target_compile_options(ae_parameter_core_tests PRIVATE
        $<$<CXX_COMPILER_ID:Clang,GNU>:-Wall;-Wextra;-Wpedantic;-Werror>
    )
    add_test(NAME ae_parameter_core_tests COMMAND ae_parameter_core_tests)
endif()
