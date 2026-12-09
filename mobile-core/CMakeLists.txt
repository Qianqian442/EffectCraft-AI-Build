cmake_minimum_required(VERSION 3.22)
project(ae_mobile_core LANGUAGES CXX)

add_library(ae_mobile_parameter STATIC
    parameter/parameter_controller.cpp
)
target_include_directories(ae_mobile_parameter PUBLIC
    ${CMAKE_CURRENT_SOURCE_DIR}/parameter
)
target_compile_features(ae_mobile_parameter PUBLIC cxx_std_17)
set_target_properties(ae_mobile_parameter PROPERTIES
    CXX_EXTENSIONS OFF
    POSITION_INDEPENDENT_CODE ON
)
if(ANDROID)
    target_compile_options(ae_mobile_parameter PRIVATE
        -Wall -Wextra -Wpedantic -Wconversion -Wshadow
        -fvisibility=hidden
    )
else()
    target_compile_options(ae_mobile_parameter PRIVATE
        -Wall -Wextra -Wpedantic -Wconversion -Wshadow
    )
    enable_testing()
    add_executable(parameter_controller_test tests/parameter_controller_test.cpp)
    target_link_libraries(parameter_controller_test PRIVATE ae_mobile_parameter)
    add_test(NAME parameter_controller_test COMMAND parameter_controller_test)
endif()
