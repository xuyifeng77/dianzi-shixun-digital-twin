/* =====================================================================
 * rfid_check.ino（v2）—— RC522 连通性诊断
 * ---------------------------------------------------------------------
 * v2 改动：判据收紧。只有 0x91 / 0x92 才算"真在线"，
 *          其它任何值（0x00 / 0xFF / 0x04 …）一律判"通信不可靠"。
 *          并连读 5 次，看读数是否稳定 —— 不稳定就是接触/时序问题。
 *
 * 接线：
 *   SDA(SS)->D10  SCK->D13  MOSI->D11  MISO->D12
 *   GND->GND  RST->3.3V  3.3V->3.3V   IRQ 空着
 *
 * 串口 115200。判读：
 *   5 次都是 0x91/0x92 且稳定 -> 模块正常，刷卡应出 UID
 *   出现 0x04/0x90/0x93 等"像但不对"的值 -> 位错位：换短线、重插、查 3.3V
 *   全 0x00 / 全 0xFF       -> 没通：查线或供电
 * ===================================================================== */

#include <SPI.h>
#include <MFRC522.h>

#define SS_PIN   10
#define RST_PIN  0xFF

MFRC522 rfid(SS_PIN, RST_PIN);

static bool isValidVersion(byte v) {
  return (v == 0x91 || v == 0x92);
}

void setup() {
  Serial.begin(115200);
  delay(300);
  SPI.begin();

  Serial.println(F("\n=== RC522 诊断 v2 ==="));
  Serial.println(F("SS=D10 SCK=D13 MOSI=D11 MISO=D12 RST=3.3V VCC=3.3V"));

  rfid.PCD_Init();
  delay(100);

  byte vals[5];
  byte ok = 0;
  bool stable = true;
  for (byte i = 0; i < 5; i++) {
    vals[i] = rfid.PCD_ReadRegister(MFRC522::VersionReg);
    if (isValidVersion(vals[i])) ok++;
    if (i > 0 && vals[i] != vals[0]) stable = false;
    delay(50);
  }

  Serial.print(F("5 次读数："));
  for (byte i = 0; i < 5; i++) {
    Serial.print(F("0x")); Serial.print(vals[i], HEX); Serial.print(' ');
  }
  Serial.println();

  if (ok >= 4 && stable) {
    Serial.println(F("=> 模块正常（0x91/0x92 且稳定）。刷卡试试。"));
  } else if (ok == 0) {
    Serial.println(F("=> 通信失败：读数不在 {0x91,0x92}。"));
    Serial.println(F("   1) 换短杜邦线（MISO 尤其）并重插到底"));
    Serial.println(F("   2) 量 3.3V 是否稳定在 3.2-3.4V"));
    Serial.println(F("   3) SDA->D10 / SCK->D13 / MOSI->D11 / MISO->D12 逐一核对"));
    Serial.println(F("   4) 仍不行 -> 模块大概率是残次品，换一块（约 8 元）"));
  } else {
    Serial.println(F("=> 读数时对时错：典型的接触不良或 SPI 时序问题。"));
    Serial.println(F("   优先换短线、重插，其次考虑降 SPI 速度或换模块。"));
  }
}

void loop() {
  if (!rfid.PICC_IsNewCardPresent()) return;
  if (!rfid.PICC_ReadCardSerial()) {
    Serial.println(F("检测到卡片但读不到序列号（卡型不对或距离远）"));
    return;
  }
  Serial.print(F("UID:"));
  for (byte i = 0; i < rfid.uid.size; i++) {
    Serial.print(rfid.uid.uidByte[i] < 0x10 ? " 0" : " ");
    Serial.print(rfid.uid.uidByte[i], HEX);
  }
  Serial.println();
  rfid.PICC_HaltA();
  rfid.PCD_StopCrypto1();
  delay(800);
}
