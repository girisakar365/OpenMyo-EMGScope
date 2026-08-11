void setup() {
  // Start CDC / Hardware Serial
  Serial.begin(115200);

  // Allow native USB stack up to 3 seconds to register in Linux
  uint32_t start = millis();
  while (!Serial && (millis() - start < 3000)) {
    delay(10);
  }

  Serial.println("\n=================================");
  Serial.println(" ESP32-S3 BOOT SUCCESSFUL! ");
  Serial.println("=================================");
}

void loop() {
  static uint32_t count = 0;
  Serial.printf("Alive tick: %lu | Uptime: %lu ms\n", count++, millis());
  delay(500);
}