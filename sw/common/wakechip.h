// wakechip.h - tiny bare-metal support library for WakeChip programs.
#ifndef WAKECHIP_H
#define WAKECHIP_H
#include <stdint.h>

#define UART_TX   (*(volatile uint32_t *)0x10000000u)
#define SIM_EXIT  (*(volatile uint32_t *)0x10000004u)

static inline void wc_putc(char c) { UART_TX = (uint8_t)c; }
static inline void wc_puts(const char *s) { while (*s) wc_putc(*s++); }

static inline void wc_putu(uint32_t v) {
  char buf[11];
  int i = 0;
  do { buf[i++] = (char)('0' + v % 10u); v /= 10u; } while (v);
  while (i) wc_putc(buf[--i]);
}
static inline void wc_puti(int32_t v) {
  if (v < 0) { wc_putc('-'); wc_putu((uint32_t)(-(int64_t)v)); }
  else wc_putu((uint32_t)v);
}
static inline void wc_puthex(uint32_t v) {
  for (int s = 28; s >= 0; s -= 4) wc_putc("0123456789abcdef"[(v >> s) & 15u]);
}

static inline uint32_t rdcycle(void) {
  uint32_t c;
  __asm__ volatile("rdcycle %0" : "=r"(c));
  return c;
}
static inline uint32_t rdinstret(void) {
  uint32_t c;
  __asm__ volatile("rdinstret %0" : "=r"(c));
  return c;
}
#endif
