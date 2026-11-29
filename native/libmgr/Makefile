# SPDX-License-Identifier: MPL-2.0
# Host build for tests, and an ARMv7 compile check with the toolkit's exact flags.
BUILD ?= ../../build/native
HOST_CFLAGS := -std=c11 -O2 -Wall -Wextra -Werror -fsanitize=address,undefined -g
ARM_CFLAGS := --target=arm-linux-gnueabi -march=armv7-a -marm -mfloat-abi=softfp -mfpu=neon \
	-fPIC -fno-stack-protector -fno-builtin-memcmp -fno-builtin-bcmp -fvisibility=hidden \
	-O2 -Wall -Wextra -Werror -ffreestanding -nostdinc

.PHONY: all host arm clean
all: host arm
host: $(BUILD)/lm_probe
arm: $(BUILD)/lm_arm.o

$(BUILD)/lm_probe: lm.c lm.h lm_platform.h lm_probe.c
	@mkdir -p $(BUILD)
	cc $(HOST_CFLAGS) -o $@ lm.c lm_probe.c

# Freestanding: the same declarations the toolkit's rx3_platform.h provides.
$(BUILD)/lm_arm.o: lm.c lm.h lm_platform.h arm_shim.h
	@mkdir -p $(BUILD)
	clang $(ARM_CFLAGS) -include arm_shim.h -DLM_FREESTANDING -c -o $@ lm.c
	@llvm-nm -u $@ 2>/dev/null || nm -u $@

clean:
	rm -rf $(BUILD)
