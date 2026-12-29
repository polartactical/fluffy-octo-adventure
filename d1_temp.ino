#include <OneWire.h>
#include <DallasTemperature.h>
#include <ESP8266WiFi.h>
#include <WiFiManager.h> // https://github.com/tzapu/WiFiManager
#include <math.h>

// Hardware: WeMos D1 mini, DS18B20 data on D5 (with a 4.7k pull-up).
#define ONE_WIRE_BUS D5

// Set these to match your receiver. Use a private/trusted network: transport
// is plain TCP and the shared key is visible to anyone monitoring the connection.
const char* server = "VPSServerAddress";
const uint16_t port = 8888;
const char* secret_key = "CHANGE_ME_TO_A_LONG_RANDOM_SECRET";
const char* sensor_name = "NameOfSensor-Location";

const uint64_t SLEEP_US = 295ULL * 1000000ULL;
const unsigned long WIFI_TIMEOUT_MS = 20000;
const unsigned long SOCKET_TIMEOUT_MS = 5000;
const unsigned long RETRY_SLEEP_US = 60ULL * 1000000ULL;

OneWire oneWire(ONE_WIRE_BUS);
DallasTemperature sensors(&oneWire);

void sleepFor(uint64_t microseconds) {
  WiFi.disconnect(true);
  ESP.deepSleep(microseconds);
  delay(100); // Allow deep-sleep transition.
}

void setup() {
  Serial.begin(9600);
  Serial.println();

  sensors.begin();
  if (sensors.getDeviceCount() == 0) {
    Serial.println("No DS18B20 found");
    sleepFor(RETRY_SLEEP_US);
    return;
  }

  WiFi.mode(WIFI_STA);
  WiFiManager wifiManager;
  wifiManager.setConfigPortalTimeout(180);
  wifiManager.setConnectTimeout(20);
  if (!wifiManager.autoConnect("TemperatureSensor-Setup")) {
    Serial.println("WiFi connection failed");
    sleepFor(RETRY_SLEEP_US);
    return;
  }
}

void loop() {
  sensors.requestTemperatures();
  const float temperature = sensors.getTempCByIndex(0);
  if (temperature == DEVICE_DISCONNECTED_C || !isfinite(temperature) ||
      temperature < -55.0f || temperature > 125.0f ||
      temperature == 85.0f) {
    // 85 C can mean a DS18B20 has not completed conversion. This also
    // discards a genuine 85 C reading; remove if that is expected.
    Serial.println("Invalid or incomplete temperature reading");
    sleepFor(RETRY_SLEEP_US);
    return;
  }

  WiFiClient client;
  client.setTimeout(SOCKET_TIMEOUT_MS);
  if (!client.connect(server, port, WIFI_TIMEOUT_MS)) {
    Serial.println("Could not connect to receiver");
    sleepFor(RETRY_SLEEP_US);
    return;
  }

  // Match the newline-framed UTF-8 CSV protocol on server.py.
  client.print(secret_key);
  client.print(',');
  client.print(sensor_name);
  client.print(',');
  client.println(temperature, 2);

  // Wait for a DB-backed acknowledgement; no success is assumed on send.
  String response = client.readStringUntil('\n');
  client.stop();
  if (response == "OK") {
    Serial.printf("Stored reading: %.2f C\n", temperature);
    sleepFor(SLEEP_US);
  } else {
    Serial.println("Receiver did not acknowledge reading");
    sleepFor(RETRY_SLEEP_US);
  }
}
