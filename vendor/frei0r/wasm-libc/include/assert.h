#ifndef AE_FREI0R_ASSERT_H
#define AE_FREI0R_ASSERT_H
#define assert(expression) ((expression) ? (void)0 : __builtin_trap())
#endif
