/* =====================================================================
 * rfid_check.ino —— RC522 连通性诊断（独立小程序，不影响 UNO_Node）
 * ---------------------------------------------------------------------
 * 用途：刷不出卡时，先用它判断"是接线/供电问题，还是刷卡方式问题"。
 *
 * 接线（必须与 UNO_Node 一致）：
 *   RC522 丝印        UNO
 *   SDA (NSS/SS)  ->  D10
 *   SCK           ->  D13
 *   MOSI          ->  D11
 *   MISO          ->  D12
 *   GND           ->  GND
 *   RST           ->  3.3V（常高；接 5V 超规格，尽量别）
 *   3.3V          ->  3.3V（绝不是 5V）
 *
 * 打开串口监视器 115200，看第一行：
 *   0x91 / 0x92  -> 模块在线，可以刷卡
 *   0x00 / 0xFF  -> SPI 完全没通，按串口提示查线
 * ===================================================================== */

#include <SPI.h>
#include <MFRC522.h>

#define SS_PIN   10
#define RST_PIN  0xFF          /* 0xFF = 不占用复位脚，靠 RST 硬件常高 */

MFRC522 rfid(SS_PIN, RST_PIN);

static void printUid() {
  Serial.print(F("UID:"));
  for (byte i = 0; i < rfid.uid.size; i++) {
    Serial.print(rfid.uid.uidByte[i] < 0x10 ? " 0" : " ");
    Serial.print(rfid.uid.uidByte[i], HEX);
  }
  Serial.println();
}

void setup() {
  Serial.begin(115200);
  delay(300);
  SPI.begin();

  Serial.println(F("\n=== RC522 诊断 ==="));
  Serial.println(F("SS=D10  SCK=D13  MOSI=D11  MISO=D12  RST=3.3V  VCC=3.3V"));

  rfid.PCD_Init();
  delay(100);

  byte ver = rfid.PCD_ReadRegister(MFRC522::VersionReg);
  Serial.print(F("VersionReg = 0x"));
  Serial.println(ver, HEX);

  if (ver == 0x00 || ver == 0xFF) {
    Serial.println(F("=> SPI 没通。按顺序查："));
    Serial.println(F("   1) 3.3V 是否真的 3.3V（不是 5V，也不是没接）"));
    Serial.println(F("   2) GND 是否接好"));
    Serial.println(F("   3) SDA->D10 / SCK->D13 / MOSI->D11 / MISO->D12 有无插错位"));
    Serial.println(F("   4) RST 是否拉到 3.3V（悬空会一直复位）"));
    Serial.println(F("   5) 杜邦线是否插到底、排针有无虚焊"));
  } else {
    Serial.println(F("=> 模块在线，刷卡（距离 <3 cm，13.56 MHz Mifare 卡）"));
  }
}

void loop() {
  if (!rfid.PICC_IsNewCardPresent()) return;
  if (!rfid.PICC_ReadCardSerial()) {
    Serial.println(F("检测到卡片但读不到序列号（可能不是 Mifare 卡）"));
    return;
  }
  printUid();
  rfid.PICC_HaltA();
  rfid.PCD_StopCrypto1();
  delay(800);
}
