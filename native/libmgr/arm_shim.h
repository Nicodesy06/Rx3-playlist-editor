/* SPDX-License-Identifier: MPL-2.0
 * Stand-in for the toolkit's mod/modules/core/api/rx3_platform.h, used only
 * for the standalone ARM compile check. The real module build includes the
 * toolkit header instead. */
typedef unsigned int size_t; typedef int ssize_t; typedef long off_t;
typedef unsigned char uint8_t; typedef unsigned short uint16_t;
typedef unsigned int uint32_t; typedef unsigned long long uint64_t;
extern int open(const char *, int, ...); extern ssize_t read(int, void *, size_t);
extern ssize_t write(int, const void *, size_t); extern int close(int);
extern off_t lseek(int, off_t, int); extern void *memcpy(void *, const void *, size_t);
extern void *memset(void *, int, size_t); extern int memcmp(const void *, const void *, size_t);
#define O_RDONLY 0
#define O_WRONLY 1
#define O_CREAT 0100
#define O_APPEND 02000
#define SEEK_SET 0
#define SEEK_END 2
