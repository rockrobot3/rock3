/* SPDX-License-Identifier: Apache-2.0 */
/*
 * 测试专用 LD_PRELOAD 假 chardev 垫片（非产品源码）：容器无 GPIO/I2C 真件时，
 * 拦截 open/open64/openat/openat64/ioctl/read/write/close，在用户态模拟
 * /dev/gpiochipN（UAPI v1 句柄请求/读写电平）与 /dev/i2c-N（I2C_SLAVE + INA219
 * 寄存器读写），供 rr-hal 的 hw_chardev_shim 集成用例走完整 ioctl/IO 序列。
 *
 * 触发门：环境变量 RR3_HW_SHIM=1；未置位一律透传真实 libc。
 * 变体：路径含 gpiochip9 → 请求句柄回 EBUSY；路径含 i2c-9 → 0x00 配置寄存器
 * 读回 0x1234（坏器件 ID）。其余路径：gpiochip 正常、i2c 正常（0x00=0x399F、
 * 0x02=0x1F40 即 4000mV、0x04=0xFF9C 即 -100 电流）。
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define SHIM_MAX_FD 256

enum shim_kind {
  K_NONE = 0,
  K_GPIO_CHIP = 1,
  K_GPIO_HANDLE = 2,
  K_I2C = 3,
};

static int g_kind[SHIM_MAX_FD];
static int g_num[SHIM_MAX_FD];
static uint8_t g_gpio_vals[SHIM_MAX_FD][64];
static uint8_t g_i2c_last_reg[SHIM_MAX_FD];
static int g_i2c_has_reg[SHIM_MAX_FD];
static uint16_t g_i2c_regs[SHIM_MAX_FD][256];

static int (*real_open)(const char *, int, ...);
static int (*real_openat)(int, const char *, int, ...);
static int (*real_ioctl)(int, unsigned long, ...);
static ssize_t (*real_write)(int, const void *, size_t);
static ssize_t (*real_read)(int, void *, size_t);
static int (*real_close)(int);
static int g_inited;

static void shim_init(void) {
  if (g_inited) {
    return;
  }
  g_inited = 1;
  real_open = dlsym(RTLD_NEXT, "open");
  real_openat = dlsym(RTLD_NEXT, "openat");
  real_ioctl = dlsym(RTLD_NEXT, "ioctl");
  real_write = dlsym(RTLD_NEXT, "write");
  real_read = dlsym(RTLD_NEXT, "read");
  real_close = dlsym(RTLD_NEXT, "close");
}

static int shim_enabled(void) {
  const char *v = getenv("RR3_HW_SHIM");
  return v != NULL && strcmp(v, "1") == 0;
}

static int shim_tail_num(const char *path, const char *prefix) {
  const char *p = strstr(path, prefix);
  if (p == NULL) {
    return -1;
  }
  return atoi(p + strlen(prefix));
}

static void shim_track(int fd, const char *path) {
  if (fd < 0 || fd >= SHIM_MAX_FD || path == NULL) {
    return;
  }
  if (strstr(path, "gpiochip") != NULL) {
    g_kind[fd] = K_GPIO_CHIP;
    g_num[fd] = shim_tail_num(path, "gpiochip");
  } else if (strstr(path, "i2c-") != NULL) {
    g_kind[fd] = K_I2C;
    g_num[fd] = shim_tail_num(path, "i2c-");
    g_i2c_has_reg[fd] = 0;
  }
}

static int shim_open_path(int dirfd, const char *path, int flags, mode_t mode) {
  shim_init();
  int fd = (dirfd < 0) ? real_open(path, flags, mode)
                       : real_openat(dirfd, path, flags, mode);
  if (shim_enabled()) {
    shim_track(fd, path);
  }
  return fd;
}

int open(const char *path, int flags, ...) {
  mode_t mode = 0;
  if (flags & (O_CREAT | O_TMPFILE)) {
    va_list ap;
    va_start(ap, flags);
    mode = (mode_t)va_arg(ap, int);
    va_end(ap);
  }
  return shim_open_path(-1, path, flags, mode);
}

int open64(const char *path, int flags, ...) {
  mode_t mode = 0;
  if (flags & (O_CREAT | O_TMPFILE)) {
    va_list ap;
    va_start(ap, flags);
    mode = (mode_t)va_arg(ap, int);
    va_end(ap);
  }
  return shim_open_path(-1, path, flags, mode);
}

int openat(int dirfd, const char *path, int flags, ...) {
  mode_t mode = 0;
  if (flags & (O_CREAT | O_TMPFILE)) {
    va_list ap;
    va_start(ap, flags);
    mode = (mode_t)va_arg(ap, int);
    va_end(ap);
  }
  return shim_open_path(dirfd, path, flags, mode);
}

int openat64(int dirfd, const char *path, int flags, ...) {
  mode_t mode = 0;
  if (flags & (O_CREAT | O_TMPFILE)) {
    va_list ap;
    va_start(ap, flags);
    mode = (mode_t)va_arg(ap, int);
    va_end(ap);
  }
  return shim_open_path(dirfd, path, flags, mode);
}

struct shim_gpio_handle_request {
  uint32_t lineoffsets[64];
  uint32_t flags;
  uint8_t default_values[64];
  uint8_t consumer_label[32];
  uint32_t lines;
  int fd;
};

int ioctl(int fd, unsigned long req, ...) {
  shim_init();
  va_list ap;
  va_start(ap, req);
  unsigned long raw = va_arg(ap, unsigned long);
  va_end(ap);
  void *arg = (void *)raw;
  if (!shim_enabled() || fd < 0 || fd >= SHIM_MAX_FD) {
    return real_ioctl(fd, req, arg);
  }
  if (g_kind[fd] == K_GPIO_CHIP && req == 0xC16CB403UL) {
    if (g_num[fd] == 9) {
      errno = EBUSY;
      return -1;
    }
    struct shim_gpio_handle_request *r =
        (struct shim_gpio_handle_request *)arg;
    if (r->lines != 1 || r->flags != 2) {
      errno = EINVAL;
      return -1;
    }
    int h = real_open("/dev/null", O_RDWR | O_CLOEXEC, 0);
    if (h < 0) {
      return -1;
    }
    if (h >= SHIM_MAX_FD) {
      real_close(h);
      errno = EMFILE;
      return -1;
    }
    g_kind[h] = K_GPIO_HANDLE;
    memset(g_gpio_vals[h], 0, sizeof(g_gpio_vals[h]));
    g_gpio_vals[h][0] = r->default_values[0];
    r->fd = h;
    return 0;
  }
  if (g_kind[fd] == K_GPIO_HANDLE &&
      (req == 0xC040B408UL || req == 0xC040B409UL)) {
    uint8_t *values = (uint8_t *)arg;
    if (req == 0xC040B409UL) {
      memcpy(g_gpio_vals[fd], values, 64);
    } else {
      memcpy(values, g_gpio_vals[fd], 64);
    }
    return 0;
  }
  if (g_kind[fd] == K_I2C && req == 0x0703UL) {
    if ((int)raw != 0x40) {
      errno = ENXIO;
      return -1;
    }
    return 0;
  }
  return real_ioctl(fd, req, arg);
}

ssize_t write(int fd, const void *buf, size_t count) {
  shim_init();
  if (!shim_enabled() || fd < 0 || fd >= SHIM_MAX_FD ||
      g_kind[fd] != K_I2C) {
    return real_write(fd, buf, count);
  }
  const uint8_t *b = (const uint8_t *)buf;
  if (count == 1) {
    g_i2c_last_reg[fd] = b[0];
    g_i2c_has_reg[fd] = 1;
    return 1;
  }
  if (count == 3) {
    g_i2c_regs[fd][b[0]] = (uint16_t)(((uint16_t)b[1] << 8) | b[2]);
    return 3;
  }
  errno = EIO;
  return -1;
}

ssize_t read(int fd, void *buf, size_t count) {
  shim_init();
  if (!shim_enabled() || fd < 0 || fd >= SHIM_MAX_FD ||
      g_kind[fd] != K_I2C) {
    return real_read(fd, buf, count);
  }
  if (count != 2 || !g_i2c_has_reg[fd]) {
    errno = EIO;
    return -1;
  }
  uint8_t reg = g_i2c_last_reg[fd];
  uint16_t val = g_i2c_regs[fd][reg];
  if (reg == 0x00) {
    val = (g_num[fd] == 9) ? 0x1234 : 0x399F;
  } else if (reg == 0x02) {
    val = 0x1F40;
  } else if (reg == 0x04) {
    val = 0xFF9C;
  }
  uint8_t *b = (uint8_t *)buf;
  b[0] = (uint8_t)(val >> 8);
  b[1] = (uint8_t)(val & 0xff);
  return 2;
}

int close(int fd) {
  shim_init();
  if (fd >= 0 && fd < SHIM_MAX_FD) {
    g_kind[fd] = K_NONE;
  }
  return real_close(fd);
}
