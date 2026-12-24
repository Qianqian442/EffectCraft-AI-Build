/*
 * Ae frei0r 1.x -> EffectCraft API-v1 bridge.
 * Copyright (c) 2026 Ae contributors.
 * SPDX-License-Identifier: MIT OR Apache-2.0
 *
 * This host adapter is independent Ae code. The upstream frei0r filter compiled
 * with it retains its own copyright and GPL license; see vendor/frei0r/UPSTREAM.md.
 */

#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include "frei0r.h"
#include "ec_plugin_config.h"

#ifndef EC_PLUGIN_MANIFEST
#error "EC_PLUGIN_MANIFEST must be supplied by the build script"
#endif
#ifndef EC_PARAM_COUNT
#error "EC_PARAM_COUNT must be supplied by the build script"
#endif
#ifndef EC_EXPECTED_PARAM_TYPES
#error "EC_EXPECTED_PARAM_TYPES must be supplied by the build script"
#endif

#define EC_MAX_DIM 2048u
#define EC_MAX_PIXELS 33554432u
#define EC_FRAME_LIMIT (1024u * 1024u * 1024u)
#define EC_PLUGIN_HEAP_SIZE (256u * 1024u)

static unsigned char g_plugin_heap[EC_PLUGIN_HEAP_SIZE] __attribute__((aligned(16)));
static size_t g_plugin_heap_used = 0;
static const int g_expected_types[EC_PARAM_COUNT ? EC_PARAM_COUNT : 1] = EC_EXPECTED_PARAM_TYPES;
static f0r_plugin_info_t g_plugin_info;
static int g_param_count = 0;
static int g_param_types[EC_PARAM_COUNT ? EC_PARAM_COUNT : 1];
static int g_manifest_state = 0;
static int g_init_state = 0;
static f0r_instance_t g_instance = NULL;
static unsigned int g_instance_width = 0;
static unsigned int g_instance_height = 0;
static uint32_t g_tile_in[EC_MAX_DIM * EC_MAX_DIM] __attribute__((aligned(16)));
static uint32_t g_tile_out[EC_MAX_DIM * EC_MAX_DIM] __attribute__((aligned(16)));
extern unsigned char __heap_base;

void *memcpy(void *destination, const void *source, size_t count)
{
    unsigned char *dst = (unsigned char *)destination;
    const unsigned char *src = (const unsigned char *)source;
    for (size_t i = 0; i < count; ++i) dst[i] = src[i];
    return destination;
}

void *memset(void *destination, int value, size_t count)
{
    unsigned char *dst = (unsigned char *)destination;
    for (size_t i = 0; i < count; ++i) dst[i] = (unsigned char)value;
    return destination;
}

void *memmove(void *destination, const void *source, size_t count)
{
    unsigned char *dst = (unsigned char *)destination;
    const unsigned char *src = (const unsigned char *)source;
    if (dst < src) {
        for (size_t i = 0; i < count; ++i) dst[i] = src[i];
    } else if (dst > src) {
        for (size_t i = count; i > 0; --i) dst[i - 1] = src[i - 1];
    }
    return destination;
}

size_t strlen(const char *text)
{
    size_t count = 0;
    if (text == NULL) return 0;
    while (text[count] != '\0') ++count;
    return count;
}

int strcmp(const char *left, const char *right)
{
    while (*left != '\0' && *left == *right) { ++left; ++right; }
    return (unsigned char)*left - (unsigned char)*right;
}

char *strcpy(char *destination, const char *source)
{
    size_t i = 0;
    do { destination[i] = source[i]; } while (source[i++] != '\0');
    return destination;
}

void *malloc(size_t size)
{
    if (size == 0) size = 1;
    size_t aligned = (size + 15u) & ~(size_t)15u;
    if (aligned < size || g_plugin_heap_used > EC_PLUGIN_HEAP_SIZE ||
        aligned > EC_PLUGIN_HEAP_SIZE - g_plugin_heap_used) return NULL;
    void *result = g_plugin_heap + g_plugin_heap_used;
    g_plugin_heap_used += aligned;
    return result;
}

void *calloc(size_t count, size_t size)
{
    if (count != 0 && size > ((size_t)-1) / count) return NULL;
    size_t total = count * size;
    void *result = malloc(total);
    if (result != NULL) memset(result, 0, total);
    return result;
}

void free(void *ptr)
{
    /* The selected effects own one small instance at a time. The arena is reset
       only after f0r_destruct, avoiding unbounded per-frame heap growth. */
    (void)ptr;
}

int abs(int value) { return value < 0 ? -value : value; }

static unsigned int round_up_8(unsigned int value)
{
    return (value + 7u) & ~7u;
}

static double clamp01(double value)
{
    if (!(value == value)) return 0.0;
    if (value < 0.0) return 0.0;
    if (value > 1.0) return 1.0;
    return value;
}

static float clamp01f(float value)
{
    if (!(value == value)) return 0.0f;
    if (value < 0.0f) return 0.0f;
    if (value > 1.0f) return 1.0f;
    return value;
}

static unsigned char to_u8(float value)
{
    return (unsigned char)(clamp01f(value) * 255.0f + 0.5f);
}

static int prepare_plugin(void)
{
    if (g_manifest_state != 0) return g_manifest_state > 0;
    if (!g_init_state) {
        if (f0r_init() == 0) {
            g_manifest_state = -1;
            return 0;
        }
        g_init_state = 1;
    }

    memset(&g_plugin_info, 0, sizeof(g_plugin_info));
    f0r_get_plugin_info(&g_plugin_info);
    if (g_plugin_info.plugin_type != F0R_PLUGIN_TYPE_FILTER ||
        (g_plugin_info.color_model != F0R_COLOR_MODEL_RGBA8888 &&
         g_plugin_info.color_model != F0R_COLOR_MODEL_BGRA8888) ||
        g_plugin_info.frei0r_version > FREI0R_MAJOR_VERSION ||
        g_plugin_info.num_params != EC_PARAM_COUNT ||
        g_plugin_info.num_params < 0 ||
        g_plugin_info.name == NULL || g_plugin_info.name[0] == '\0') {
        g_manifest_state = -1;
        return 0;
    }

    g_param_count = g_plugin_info.num_params;
    for (int i = 0; i < g_param_count; ++i) {
        f0r_param_info_t info;
        memset(&info, 0, sizeof(info));
        f0r_get_param_info(&info, i);
        if (info.name == NULL || info.type != g_expected_types[i] ||
            (info.type != F0R_PARAM_DOUBLE && info.type != F0R_PARAM_BOOL &&
             info.type != F0R_PARAM_COLOR && info.type != F0R_PARAM_POSITION)) {
            g_manifest_state = -1;
            return 0;
        }
        g_param_types[i] = info.type;
    }

    g_manifest_state = 1;
    return 1;
}

int32_t ec_api_version(void) { return 1; }

int32_t ec_manifest_ptr(void)
{
    if (!prepare_plugin()) return 0;
    return (int32_t)(uintptr_t)EC_PLUGIN_MANIFEST;
}

int32_t ec_manifest_len(void)
{
    if (!prepare_plugin()) return 0;
    return (int32_t)strlen(EC_PLUGIN_MANIFEST);
}

int32_t ec_alloc(int32_t bytes)
{
    if (bytes <= 0 || (uint32_t)bytes > EC_FRAME_LIMIT) return 0;
    uintptr_t base = (uintptr_t)&__heap_base;
    base = (base + 15u) & ~(uintptr_t)15u;
    uintptr_t end = base + (uintptr_t)(uint32_t)bytes;
    if (end < base || end > EC_FRAME_LIMIT) return 0;
    uint32_t current_pages = __builtin_wasm_memory_size(0);
    uint64_t current_bytes = (uint64_t)current_pages * 65536u;
    if ((uint64_t)end > current_bytes) {
        uint64_t extra = (uint64_t)end - current_bytes;
        uint32_t pages = (uint32_t)((extra + 65535u) / 65536u);
        uint32_t grown = __builtin_wasm_memory_grow(0, pages);
        if (grown == (uint32_t)-1) return 0;
    }
    return (int32_t)base;
}

static void destroy_instance(void)
{
    if (g_instance != NULL) {
        f0r_destruct(g_instance);
        g_instance = NULL;
        g_instance_width = 0;
        g_instance_height = 0;
        // The selected frei0r filters allocate only their instance object.
        // Reset the module-local arena after the destructor has released it.
        g_plugin_heap_used = 0;
        g_plugin_heap_used = 0;
    }
}

static int ensure_instance(unsigned int width, unsigned int height)
{
    if (g_instance != NULL && width == g_instance_width && height == g_instance_height) return 1;
    destroy_instance();
    g_instance = f0r_construct(width, height);
    if (g_instance == NULL) return 0;
    g_instance_width = width;
    g_instance_height = height;
    return 1;
}

static void apply_parameters(const double *flat, unsigned int frame_width, unsigned int frame_height)
{
    int offset = 0;
    for (int i = 0; i < g_param_count; ++i) {
        if (g_param_types[i] == F0R_PARAM_DOUBLE || g_param_types[i] == F0R_PARAM_BOOL) {
            double value = g_param_types[i] == F0R_PARAM_BOOL
                ? (flat[offset] >= 0.5 ? 1.0 : 0.0) : clamp01(flat[offset]);
            f0r_set_param_value(g_instance, &value, i);
            ++offset;
        } else if (g_param_types[i] == F0R_PARAM_COLOR) {
            f0r_param_color_t value;
            value.r = (float)clamp01(flat[offset]);
            value.g = (float)clamp01(flat[offset + 1]);
            value.b = (float)clamp01(flat[offset + 2]);
            f0r_set_param_value(g_instance, &value, i);
            offset += 4;
        } else if (g_param_types[i] == F0R_PARAM_POSITION) {
            f0r_param_position_t value;
            value.x = clamp01(flat[offset] / (double)frame_width);
            value.y = clamp01(flat[offset + 1] / (double)frame_height);
            f0r_set_param_value(g_instance, &value, i);
            offset += 2;
        }
    }
}

static void read_rgba(const float *pixel, unsigned char *rgba)
{
    float alpha = clamp01f(pixel[3]);
    float red = 0.0f, green = 0.0f, blue = 0.0f;
    if (alpha > 0.000001f) {
        red = clamp01f(pixel[0] / alpha);
        green = clamp01f(pixel[1] / alpha);
        blue = clamp01f(pixel[2] / alpha);
    }
    rgba[0] = to_u8(red);
    rgba[1] = to_u8(green);
    rgba[2] = to_u8(blue);
    rgba[3] = to_u8(alpha);
}

static void write_rgba(const unsigned char *pixel, float *rgba)
{
    float alpha = (float)pixel[3] / 255.0f;
    rgba[0] = ((float)pixel[0] / 255.0f) * alpha;
    rgba[1] = ((float)pixel[1] / 255.0f) * alpha;
    rgba[2] = ((float)pixel[2] / 255.0f) * alpha;
    rgba[3] = alpha;
}

int32_t ec_render(int32_t pixels_ptr, int32_t width_arg, int32_t height_arg,
                  int32_t params_ptr, int32_t params_len, double time, double scale)
{
    (void)scale;
    if (!prepare_plugin()) return -10;
    if (pixels_ptr <= 0 || params_ptr <= 0 || width_arg <= 0 || height_arg <= 0 ||
        params_len != g_param_count) return -11;

    unsigned int width = (unsigned int)width_arg;
    unsigned int height = (unsigned int)height_arg;
    uint64_t pixel_count = (uint64_t)width * (uint64_t)height;
    if (pixel_count == 0 || pixel_count > EC_MAX_PIXELS) return -12;

    float *pixels = (float *)(uintptr_t)(uint32_t)pixels_ptr;
    const double *flat = (const double *)(uintptr_t)(uint32_t)params_ptr;

    for (unsigned int top = 0; top < height; top += EC_MAX_DIM) {
        unsigned int core_h = height - top;
        if (core_h > EC_MAX_DIM) core_h = EC_MAX_DIM;
        unsigned int tile_h = round_up_8(core_h);

        for (unsigned int left = 0; left < width; left += EC_MAX_DIM) {
            unsigned int core_w = width - left;
            if (core_w > EC_MAX_DIM) core_w = EC_MAX_DIM;
            unsigned int tile_w = round_up_8(core_w);
            if (tile_w == 0 || tile_h == 0 || tile_w > EC_MAX_DIM || tile_h > EC_MAX_DIM) return -13;
            if (!ensure_instance(tile_w, tile_h)) return -14;

            for (unsigned int y = 0; y < tile_h; ++y) {
                unsigned int source_y = top + (y < core_h ? y : core_h - 1);
                for (unsigned int x = 0; x < tile_w; ++x) {
                    unsigned int source_x = left + (x < core_w ? x : core_w - 1);
                    const float *source = pixels + (((size_t)source_y * width + source_x) * 4u);
                    unsigned char rgba[4];
                    read_rgba(source, rgba);
                    unsigned char *destination = (unsigned char *)(g_tile_in + ((size_t)y * tile_w + x));
                    if (g_plugin_info.color_model == F0R_COLOR_MODEL_RGBA8888) {
                        destination[0] = rgba[0]; destination[1] = rgba[1];
                    } else {
                        destination[0] = rgba[2]; destination[1] = rgba[1];
                    }
                    destination[2] = g_plugin_info.color_model == F0R_COLOR_MODEL_RGBA8888 ? rgba[2] : rgba[0];
                    destination[3] = rgba[3];
                }
            }

            apply_parameters(flat, width, height);
            f0r_update(g_instance, time, g_tile_in, g_tile_out);

            for (unsigned int y = 0; y < core_h; ++y) {
                for (unsigned int x = 0; x < core_w; ++x) {
                    unsigned int destination_x = left + x;
                    unsigned int destination_y = top + y;
                    const unsigned char *source =
                        (const unsigned char *)(g_tile_out + ((size_t)y * tile_w + x));
                    unsigned char rgba[4];
                    if (g_plugin_info.color_model == F0R_COLOR_MODEL_RGBA8888) {
                        rgba[0] = source[0]; rgba[1] = source[1]; rgba[2] = source[2];
                    } else {
                        rgba[0] = source[2]; rgba[1] = source[1]; rgba[2] = source[0];
                    }
                    rgba[3] = source[3];
                    float *destination = pixels + (((size_t)destination_y * width + destination_x) * 4u);
                    write_rgba(rgba, destination);
                }
            }
        }
    }
    return 0;
}
