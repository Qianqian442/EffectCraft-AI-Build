#ifndef AE_FREI0R_STDINT_H
#define AE_FREI0R_STDINT_H
typedef signed char int8_t;
typedef unsigned char uint8_t;
typedef signed short int16_t;
typedef unsigned short uint16_t;
typedef signed int int32_t;
typedef unsigned int uint32_t;
typedef signed long long int64_t;
typedef unsigned long long uint64_t;
typedef signed int intptr_t;
typedef unsigned int uintptr_t;
typedef unsigned int uint_fast32_t;
typedef unsigned long long uint_fast64_t;
#define INT32_MAX 2147483647
#define UINT32_MAX 4294967295U
#define SIZE_MAX ((size_t)-1)
#define UINT64_MAX 18446744073709551615ULL
#endif
