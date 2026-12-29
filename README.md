# ESP8266 / DS18B20 temperature telemetry

A WeMos D1 mini reads a DS18B20 on **D5** and sends a measurement to a Python TCP receiver, which stores it in MariaDB/MySQL for Grafana.

## Improvements in this branch
- Fix WiFiManager instance typo and remove the conflicting empty-SSID WiFi connection.
- Reject disconnected/out-of-range sensor readings and retry after short sleep.
- Use newline-framed TCP messages with bounded reads, timeouts, and an **OK** acknowledgement only after a successful database insert.
- Reject malformed data and use **parameterized SQL**, preventing SQL injection.
- Configure database credentials and the shared key through environment variables, not source.
- Replace the database-activity-triggered process killer with a passive freshness monitor; supervise the service using systemd.
- Add database indexes, receiver unit tests, and Python CI.

## Hardware and Arduino setup
- WeMos D1 mini (ESP8266)
- DS18B20 temperature sensor, data on D5, 4.7 kOhm pull-up to 3.3 V
- Install ESP8266 board support and the OneWire, DallasTemperature and WiFiManager libraries in Arduino IDE.
- Edit `d1_temp.ino`: set `server`, `secret_key` and `sensor_name`.
- For ESP8266 deep sleep, connect **D0/GPIO16 to RST**. Otherwise the board will not wake automatically.
- First boot opens WiFiManager setup AP `TemperatureSensor-Setup` if there is no saved Wi-Fi configuration.
- A successful upload sleeps for ~295 seconds, plus boot/connection time. A failed reading sleeps for ~60 seconds and retries after waking.
- The receiver currently uses **plain TCP**, not encryption. The key is transmitted in cleartext. Deploy only on a private/trusted network or behind an authenticated TLS gateway/VPN; do not directly expose port 8888 to the public Internet.

## Server
1. Install MariaDB/MySQL and Python 3 with `mysqlclient` (`pip install -r requirements.txt`). On some Linux distributions, also install the MySQL/MariaDB development libraries before building mysqlclient.
2. Apply `db.sql` using the database administrator account. **For existing installations:** review the table definition manually, back up your data, and add missing indexes/constraints as a migration; `CREATE TABLE IF NOT EXISTS` does not modify existing tables.
3. Create a least-privilege database account with INSERT permission on `temperature.temp_fl`; optionally grant SELECT for the freshness monitor.
4. Configure the following environment variables in a service env file with restrictive permissions (e.g. `/etc/temperature-telemetry.env`):

   ```dotenv
   TEMP_SECRET=CHANGE_ME_TO_A_LONG_RANDOM_SECRET
   TEMP_DB_HOST=localhost
   TEMP_DB_USER=sqluser
   TEMP_DB_PASSWORD=replace-with-a-strong-password
   TEMP_DB_NAME=temperature
   TEMP_HOST=0.0.0.0
   TEMP_PORT=8888
   ```

5. Run `python3 server.py` after exporting these variables. For persistent deployments adapt `deploy/temperature-server.service` to your installation paths and user, then enable it with systemd. The unit expects a dedicated `temperature` system user and a working Python with mysqlclient installed.
6. Optional: run `python3 watchdog.py` under a separate supervisor to log when no new measurements arrive. It never kills the server.

The wire format is `shared-secret,sensor-name,temperature-in-Celsius\\n`. The server replies `OK\\n` after committing to the database or `ERR\\n` on failure. Changing this protocol requires deploying the receiver before flashing the new device sketch; the original sketch and this receiver **are not protocol-compatible**.

## Tests
```bash
python3 -m unittest discover -s tests -v
python3 -m compileall -q server.py watchdog.py tests
```
Unit tests cover framing, input validation and parameterized SQL. They do not replace testing with a real MariaDB instance and ESP8266 device.

## Grafana
Configure a MySQL data source pointed at the `temperature` database, and graph measurements from `temp_fl` by `input_time`. Set server and DB session time zones consistently, preferably UTC.
