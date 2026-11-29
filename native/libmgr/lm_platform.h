/* SPDX-License-Identifier: MPL-2.0
 * Host build: system headers. Console build (inside the toolkit's core):
 * define LM_FREESTANDING after including rx3_platform.h, which declares the
 * libc subset rbp exports. fsync is part of glibc 2.13's ABI. */
#ifndef LM_PLATFORM_H
#define LM_PLATFORM_H
#ifndef LM_FREESTANDING
#include <stddef.h>
#include <stdint.h>
#include <fcntl.h>
#include <unistd.h>
#include <string.h>
#else
extern int fsync(int);
#endif
#endif
