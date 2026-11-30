/* =====================================================================
 * spi_loopback.ino —— UNO 的 SPI 自检（不需要 RC522）
 * ---------------------------------------------------------------------
 * 原理：把 D11(MOSI) 和 D12(MISO) 用一根杜邦线短接，
 *       发一个字节，看能不能原样收回来。
 *       收得回来 → UNO 的 SPI 引脚和这条通路是好的，问题在 RC522 模块
 *       收不回来 → 引脚/杜邦线/UNO 有问题，跟模块无关
 *
 * 接线（**先把 RC522 全部拔掉**）：
 *   D11 ──一根杜邦线── D12
 *   （其他什么都不接）
 *
 * 串口 115200，看结果。
 * ===================================================================== */

#include <SPI.h>

void setup() {
  Serial.begin(115200);
  delay(300);

  pinMode(SS, OUTPUT);
  digitalWrite(SS, HIGH);        /* 从机不选中，避免干扰 */

  SPI.begin();

  Serial.println(F("\n=== SPI 环回自检 ==="));
  Serial.println(F("要求：D11 与 D12 已用一根线短接，RC522 已拔掉"));

  int pass = 0;
  for (byte i = 0; i < 3; i++) {
    byte out = 0x5A;
    SPI.beginTransaction(SPISettings(1000000, MSBFIRST, SPI_MODE0));
    byte in = SPI.transfer(out);
    SPI.endTransaction();

    Serial.print(F("发送 0x")); Serial.print(out, HEX);
    Serial.print(F("  收到 0x")); Serial.println(in, HEX);
    if (in == out) pass++;
    delay(100);
  }

  Serial.println();
  if (pass == 3) {
    Serial.println(F("=> 环回 OK：UNO 的 SPI 和这根线没问题。"));
    Serial.println(F("   那么 RC522 一直读 0x00/0xFF，问题在模块本身（或它的供电/接线）。"));
  } else {
    Serial.println(F("=> 环回失败：D11/D12 这根短接线是坏的，或引脚有问题。"));
    Serial.println(F("   换一根杜邦线再试；仍失败说明 UNO 的 SPI 引脚有问题。"));
  }
}

void loop() {}
